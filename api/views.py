from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.views import APIView
from rest_framework.pagination import PageNumberPagination
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db import transaction
from datetime import timedelta
import random

from .models import Product, Category, Cart, CartItem, Order, OrderItem, Review, CustomUser
from .serializers import (
    ProductSerializer, CategorySerializer, CartSerializer, CartItemSerializer,
    OrderSerializer, OrderCreateSerializer, ReviewSerializer, ReviewCreateSerializer,
    UserSerializer
)
from .utils import send_otp_via_sms, send_email, ai_recommend_products, analyze_review_sentiment
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate

# ==================== PRODUCT VIEWSET ====================
class ProductViewSet(viewsets.ModelViewSet):
    """
    ViewSet for Product CRUD operations.
    
    CRUD Operations:
    - list(): GET /api/products/ - Get all products
    - retrieve(): GET /api/products/{id}/ - Get single product
    - create(): POST /api/products/ - Create product (admin only)
    - update(): PUT /api/products/{id}/ - Update product (admin only)
    - destroy(): DELETE /api/products/{id}/ - Delete product (admin only)
    """
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]  # Read for all, write for authenticated

    def get_queryset(self):
        """
        Filter products by category, featured status, search query.
        Example: /api/products/?category=1&featured=true&search=nike
        """
        queryset = super().get_queryset()
        
        # Filter by category
        category = self.request.query_params.get('category')
        if category:
            queryset = queryset.filter(category_id=category)
        
        # Filter by featured
        featured = self.request.query_params.get('featured')
        if featured:
            queryset = queryset.filter(featured=True)
        
        # Search by name or description
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(name__icontains=search) | queryset.filter(description__icontains=search)
        
        return queryset

    @action(detail=True, methods=['get'])
    def recommendations(self, request, pk=None):
        """
        AI-powered product recommendations.
        Custom action: GET /api/products/{id}/recommendations/
        
        @action decorator:
        - detail=True: Requires product ID in URL
        - methods=['get']: Only GET requests allowed
        """
        product = self.get_object()  # Get current product
        recs = ai_recommend_products(product.id)  # AI utility function
        serializer = ProductSerializer(recs, many=True)
        return Response(serializer.data)


# ==================== CATEGORY VIEWSET ====================
class CategoryViewSet(viewsets.ModelViewSet):
    """
    ViewSet for Category CRUD.
    Endpoints: /api/categories/
    """
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


# ==================== CART VIEWSET ====================
class CartViewSet(viewsets.ModelViewSet):
    """
    ViewSet for user's shopping cart.
    Each user has ONE cart with multiple items.
    """
    serializer_class = CartSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Return only the authenticated user's cart."""
        return Cart.objects.filter(user=self.request.user)

    def get_object(self):
        """Get or create user's cart."""
        cart, created = Cart.objects.get_or_create(user=self.request.user)
        return cart

    @action(detail=False, methods=['post'])
    def add_item(self, request):
        """
        Add product to cart.
        POST /api/cart/add_item/
        Body: {"product_id": 1, "quantity": 2}
        """
        cart, created = Cart.objects.get_or_create(user=request.user)
        product_id = request.data.get('product_id')
        quantity = request.data.get('quantity', 1)

        try:
            product = Product.objects.get(id=product_id)
        except Product.DoesNotExist:
            return Response({'error': 'Product not found'}, status=status.HTTP_404_NOT_FOUND)

        # Update or create cart item
        cart_item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            defaults={'quantity': quantity}
        )
        
        if not created:
            # Item exists, update quantity
            cart_item.quantity += quantity
            cart_item.save()

        return Response(CartSerializer(cart).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'])
    def remove_item(self, request):
        """
        Remove product from cart.
        POST /api/cart/remove_item/
        Body: {"product_id": 1}
        """
        cart = self.get_object()
        product_id = request.data.get('product_id')

        try:
            cart_item = CartItem.objects.get(cart=cart, product_id=product_id)
            cart_item.delete()
            return Response({'message': 'Item removed'}, status=status.HTTP_200_OK)
        except CartItem.DoesNotExist:
            return Response({'error': 'Item not in cart'}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=False, methods=['post'])
    def update_quantity(self, request):
        """
        Update item quantity.
        POST /api/cart/update_quantity/
        Body: {"product_id": 1, "quantity": 3}
        """
        cart = self.get_object()
        product_id = request.data.get('product_id')
        quantity = request.data.get('quantity')

        try:
            cart_item = CartItem.objects.get(cart=cart, product_id=product_id)
            cart_item.quantity = quantity
            cart_item.save()
            return Response(CartSerializer(cart).data, status=status.HTTP_200_OK)
        except CartItem.DoesNotExist:
            return Response({'error': 'Item not in cart'}, status=status.HTTP_404_NOT_FOUND)

    @action(detail=False, methods=['post'])
    def clear(self, request):
        """
        Clear all items from cart.
        POST /api/cart/clear/
        """
        cart = self.get_object()
        cart.items.all().delete()
        return Response({'message': 'Cart cleared'}, status=status.HTTP_200_OK)


# ==================== ORDER VIEWSET ====================
class OrderViewSet(viewsets.ModelViewSet):
    """
    ViewSet for Order management with Khalti integration.
    """
    serializer_class = OrderSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Return only user's orders."""
        return Order.objects.filter(user=self.request.user)

    def get_serializer_class(self):
        """Use different serializers for create vs list/retrieve."""
        if self.action == 'create':
            return OrderCreateSerializer
        return OrderSerializer

    @transaction.atomic
    @action(detail=False, methods=['post'])
    def checkout(self, request):
        """
        Create order from cart and initiate Khalti payment.
        POST /api/orders/checkout/
        Body: {
            "payment_method": "khalti",
            "shipping_address": "123 Main St, Kathmandu"
        }
        
        @transaction.atomic: Ensures all DB operations succeed or rollback
        """
        cart = get_object_or_404(Cart, user=request.user)
        
        if not cart.items.exists():
            return Response({'error': 'Cart is empty'}, status=status.HTTP_400_BAD_REQUEST)

        payment_method = request.data.get('payment_method')
        shipping_address = request.data.get('shipping_address')

        if not shipping_address:
            return Response({'error': 'Shipping address required'}, status=status.HTTP_400_BAD_REQUEST)

        # Calculate total
        total_amount = cart.total_price

        # Create order
        order = Order.objects.create(
            user=request.user,
            payment_method=payment_method,
            shipping_address=shipping_address,
            total_amount=total_amount,
            status='pending'
        )

        # Create order items from cart
        for cart_item in cart.items.all():
            OrderItem.objects.create(
                order=order,
                product=cart_item.product,
                quantity=cart_item.quantity,
                price=cart_item.product.price
            )

        # Clear cart after order creation
        cart.items.all().delete()

        # Return order details for Khalti integration
        response_data = {
            'order_id': order.id,
            'order_number': order.order_number,
            'amount': int(total_amount * 100),  # Khalti expects paisa (1 Rs = 100 paisa)
            'purchase_order_id': order.order_number,
            'purchase_order_name': f'Order {order.order_number}',
        }

        return Response(response_data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def verify_payment(self, request, pk=None):
        """
        Verify Khalti payment.
        POST /api/orders/{id}/verify_payment/
        Body: {
            "token": "khalti_token",
            "amount": 10000
        }
        """
        order = self.get_object()
        token = request.data.get('token')
        amount = request.data.get('amount')

        # TODO: Integrate with Khalti API to verify payment
        # For now, just update order status
        order.payment_status = True
        order.transaction_id = token
        order.status = 'processing'
        order.save()

        # Send confirmation email
        send_email(
            order.user.email,
            'Order Confirmation',
            f'Your order {order.order_number} has been confirmed!'
        )

        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """
        Cancel order.
        POST /api/orders/{id}/cancel/
        """
        order = self.get_object()
        
        if order.status in ['shipped', 'delivered']:
            return Response(
                {'error': 'Cannot cancel shipped/delivered orders'},
                status=status.HTTP_400_BAD_REQUEST
            )

        order.status = 'cancelled'
        order.save()

        return Response({'message': 'Order cancelled'}, status=status.HTTP_200_OK)


# ==================== REVIEW VIEWSET ====================
class ReviewViewSet(viewsets.ModelViewSet):
    """
    ViewSet for product reviews with AI sentiment analysis.
    """
    queryset = Review.objects.all()
    serializer_class = ReviewSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        """Filter reviews by product if specified."""
        queryset = super().get_queryset()
        product_id = self.request.query_params.get('product')
        if product_id:
            queryset = queryset.filter(product_id=product_id)
        return queryset

    def get_serializer_class(self):
        """Use different serializer for create."""
        if self.action == 'create':
            return ReviewCreateSerializer
        return ReviewSerializer

    def perform_create(self, serializer):
        """
        Save review and trigger AI sentiment analysis.
        perform_create: Hook called before saving serializer.
        """
        review = serializer.save(user=self.request.user)
        
        # Trigger Celery task for async sentiment analysis
        from .tasks import process_review_sentiment
        process_review_sentiment.delay(review.id)


# ==================== REGISTRATION & AUTHENTICATION ====================
class RegisterView(APIView):
    """
    Register new user with email verification.
    POST /api/auth/register/
    Body: {
        "email": "user@example.com",
        "password": "password123",
        "first_name": "John",
        "last_name": "Doe",
        "phone": "1234567890"
    }
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')
        first_name = request.data.get('first_name', '')
        last_name = request.data.get('last_name', '')
        phone = request.data.get('phone', '')

        # Validation
        if not email or not password:
            return Response(
                {'error': 'Email and password are required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Check if user already exists
        if CustomUser.objects.filter(email=email).exists():
            return Response(
                {'error': 'User with this email already exists'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Create user (not verified yet)
        user = CustomUser.objects.create_user(
            username=email,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            is_active=False  # User not active until email verified
        )

        # Generate 6-digit OTP
        otp = str(random.randint(100000, 999999))
        user.otp = otp
        user.otp_expiry = timezone.now() + timedelta(minutes=10)
        user.max_otp_try = '3'
        user.save()

        # Send OTP via email
        send_email(
            to_email=email,
            subject='Verify Your Email - E-Commerce',
            message=f'''
Hello {first_name or 'User'},

Welcome to our E-Commerce platform!

Your verification code is: {otp}

This code will expire in 10 minutes.

If you didn't request this, please ignore this email.

Best regards,
E-Commerce Team
            '''
        )

        return Response({
            'message': 'Registration successful! Please check your email for OTP verification.',
            'email': email,
            'requires_verification': True
        }, status=status.HTTP_201_CREATED)


class SendOTPView(APIView):
    """
    Send/Resend OTP for email verification.
    POST /api/auth/send-otp/
    Body: {"email": "user@example.com"}
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get('email')
        
        if not email:
            return Response({'error': 'Email required'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            user = CustomUser.objects.get(email=email)
        except CustomUser.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

        # Check if user is already verified
        if user.is_active:
            return Response({'message': 'Email already verified'}, status=status.HTTP_200_OK)

        # Check OTP try limit
        if int(user.max_otp_try) <= 0:
            return Response(
                {'error': 'Maximum OTP attempts reached. Try again later.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        # Generate 6-digit OTP
        otp = str(random.randint(100000, 999999))
        user.otp = otp
        user.otp_expiry = timezone.now() + timedelta(minutes=10)
        user.max_otp_try = str(int(user.max_otp_try) - 1)
        user.save()

        # Send OTP via email
        send_email(
            to_email=email,
            subject='Your Verification Code - E-Commerce',
            message=f'''
Hello {user.first_name or 'User'},

Your verification code is: {otp}

This code will expire in 10 minutes.

If you didn't request this, please ignore this email.

Best regards,
E-Commerce Team
            '''
        )

        return Response({
            'message': 'OTP sent successfully to your email',
            'remaining_attempts': user.max_otp_try
        }, status=status.HTTP_200_OK)


class VerifyOTPView(APIView):
    """
    Verify OTP and activate user account.
    POST /api/auth/verify-otp/
    Body: {
        "email": "user@example.com",
        "otp": "123456"
    }
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get('email')
        otp = request.data.get('otp')

        if not email or not otp:
            return Response(
                {'error': 'Email and OTP required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            user = CustomUser.objects.get(email=email)
        except CustomUser.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

        # Check if already verified
        if user.is_active:
            return Response({'message': 'Email already verified'}, status=status.HTTP_200_OK)

        # Check OTP expiry
        if user.otp_expiry < timezone.now():
            return Response({'error': 'OTP expired. Please request a new one.'}, status=status.HTTP_400_BAD_REQUEST)

        # Verify OTP
        if user.otp != otp:
            return Response({'error': 'Invalid OTP'}, status=status.HTTP_400_BAD_REQUEST)

        # Activate user and clear OTP
        user.is_active = True
        user.max_otp_try = '3'
        user.otp = None
        user.otp_expiry = None
        user.save()

        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)
        
        return Response({
            'message': 'Email verified successfully!',
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user': UserSerializer(user).data
        }, status=status.HTTP_200_OK)


class LoginView(APIView):
    """
    Login with email and password.
    POST /api/auth/login/
    Body: {
        "email": "user@example.com",
        "password": "password123"
    }
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')

        if not email or not password:
            return Response(
                {'error': 'Email and password required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            user = CustomUser.objects.get(email=email)
        except CustomUser.DoesNotExist:
            return Response(
                {'error': 'Invalid credentials'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Check if user is verified
        if not user.is_active:
            return Response(
                {
                    'error': 'Email not verified. Please verify your email first.',
                    'requires_verification': True,
                    'email': email
                },
                status=status.HTTP_403_FORBIDDEN
            )

        # Authenticate user
        user = authenticate(username=email, password=password)
        
        if not user:
            return Response(
                {'error': 'Invalid credentials'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)
        
        return Response({
            'message': 'Login successful',
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user': UserSerializer(user).data
        }, status=status.HTTP_200_OK)


# ==================== GOOGLE OAUTH ====================
class GoogleAuthView(APIView):
    """
    Handle Google OAuth login.
    POST /api/auth/google/
    Body: {
        "email": "user@gmail.com",
        "name": "John Doe",
        "google_id": "google_user_id"
    }
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get('email')
        name = request.data.get('name', '')
        google_id = request.data.get('google_id')

        if not email:
            return Response(
                {'error': 'Email required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Get or create user
        user, created = CustomUser.objects.get_or_create(
            email=email,
            defaults={
                'username': email,
                'first_name': name.split()[0] if name else '',
                'last_name': ' '.join(name.split()[1:]) if len(name.split()) > 1 else '',
                'is_active': True,  # OAuth users are auto-verified
            }
        )

        # If user was created via OAuth, they're automatically verified
        if created:
            user.is_active = True
            user.save()

        # If user exists but was not active (pending email verification), activate them
        if not user.is_active:
            user.is_active = True
            user.save()

        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)
        
        return Response({
            'message': 'Login successful',
            'is_new_user': created,
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user': UserSerializer(user).data
        }, status=status.HTTP_200_OK)


# ==================== ORDER HISTORY ====================
class OrderHistoryView(APIView):
    """
    Get paginated order history for authenticated user.
    GET /api/orders/history/?page=1
    """
    permission_classes = [permissions.IsAuthenticated]

    class OrderPagination(PageNumberPagination):
        """Custom pagination class."""
        page_size = 10
        page_size_query_param = 'page_size'
        max_page_size = 100

    def get(self, request):
        """Return user's order history with pagination."""
        orders = Order.objects.filter(user=request.user).order_by('-created_at')
        
        paginator = self.OrderPagination()
        page = paginator.paginate_queryset(orders, request)
        
        if page is not None:
            serializer = OrderSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        
        serializer = OrderSerializer(orders, many=True)
        return Response(serializer.data)