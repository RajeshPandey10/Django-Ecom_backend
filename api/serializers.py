from rest_framework import serializers
from .models import (CustomUser, Category, Product, Cart, CartItem, Order, OrderItem, Review)


class UserSerializer(serializers.ModelSerializer):
    """Serializer for CustomUser"""
    class Meta:
        model = CustomUser
        fields = ['id', 'email', 'phone', 'username']


class CategorySerializer(serializers.ModelSerializer):
    """Serializer for Category."""
    class Meta:
        model = Category
        fields = '__all__'


class ProductSerializer(serializers.ModelSerializer):
    """Serializer for Product, including rating."""
    average_rating = serializers.SerializerMethodField()
    total_reviews = serializers.SerializerMethodField()
    category_name = serializers.CharField(source='category.name', read_only=True)

    def get_average_rating(self, obj):
        return obj.productrating.average_rating if hasattr(obj, 'productrating') else 0

    def get_total_reviews(self, obj):
        return obj.productrating.total_reviews if hasattr(obj, 'productrating') else 0

    class Meta:
        model = Product
        fields = '__all__'


class CartItemSerializer(serializers.ModelSerializer):
    """Serializer for CartItem with product details and subtotal."""
    product = ProductSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), 
        source='product', 
        write_only=True
    )
    subtotal = serializers.SerializerMethodField()

    def get_subtotal(self, obj):
        return obj.subtotal

    class Meta:
        model = CartItem
        fields = ['id', 'product', 'product_id', 'quantity', 'subtotal', 'added_at']


class CartSerializer(serializers.ModelSerializer):
    """Serializer for Cart with items, totals."""
    items = CartItemSerializer(many=True, read_only=True)
    total_price = serializers.SerializerMethodField()
    total_items = serializers.SerializerMethodField()

    def get_total_price(self, obj):
        return obj.total_price

    def get_total_items(self, obj):
        return obj.total_items

    class Meta:
        model = Cart
        fields = ['id', 'user', 'items', 'total_price', 'total_items', 'created_at', 'updated_at']
        read_only_fields = ['user']


class OrderItemSerializer(serializers.ModelSerializer):
    """Serializer for OrderItem with product details and subtotal."""
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_image = serializers.ImageField(source='product.image', read_only=True)
    subtotal = serializers.SerializerMethodField()

    def get_subtotal(self, obj):
        return obj.subtotal

    class Meta:
        model = OrderItem
        fields = ['id', 'product', 'product_name', 'product_image', 'quantity', 'price', 'subtotal']


class OrderSerializer(serializers.ModelSerializer):
    """Serializer for Order with items and user details."""
    items = OrderItemSerializer(many=True, read_only=True)
    user_email = serializers.CharField(source='user.email', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    payment_method_display = serializers.CharField(source='get_payment_method_display', read_only=True)

    class Meta:
        model = Order
        fields = [
            'id', 'order_number', 'user', 'user_email', 'status', 'status_display',
            'payment_method', 'payment_method_display', 'payment_status', 
            'transaction_id', 'total_amount', 'shipping_address', 
            'items', 'created_at', 'updated_at'
        ]
        read_only_fields = ['order_number', 'user']


class OrderCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating orders."""
    items = serializers.ListField(
        child=serializers.DictField(
            child=serializers.IntegerField()
        ),
        write_only=True
    )

    class Meta:
        model = Order
        fields = ['payment_method', 'shipping_address', 'items']

    def create(self, validated_data):
        items_data = validated_data.pop('items')
        order = Order.objects.create(**validated_data)
        
        for item_data in items_data:
            product = Product.objects.get(id=item_data['product_id'])
            OrderItem.objects.create(
                order=order,
                product=product,
                quantity=item_data['quantity'],
                price=product.price
            )
        
        return order


class ReviewSerializer(serializers.ModelSerializer):
    """Serializer for Review with user details."""
    user_email = serializers.CharField(source='user.email', read_only=True)
    user_username = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = Review
        fields = ['id', 'product', 'user', 'user_email', 'user_username', 
                  'rating', 'comment', 'created_at', 'updated_at']
        read_only_fields = ['user']


class ReviewCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating reviews."""
    class Meta:
        model = Review
        fields = ['product', 'rating', 'comment']

    def validate(self, data):
        user = self.context['request'].user
        product = data['product']
        
        # Check if user already reviewed this product
        if Review.objects.filter(user=user, product=product).exists():
            raise serializers.ValidationError("You have already reviewed this product.")
        
        return data