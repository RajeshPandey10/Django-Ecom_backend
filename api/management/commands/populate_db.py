from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from api.models import Category, Product, Order, OrderItem, Review
from decimal import Decimal
import random

User = get_user_model()


class Command(BaseCommand):
    help = 'Populate database with sample data for testing'

    def handle(self, *args, **kwargs):
        self.stdout.write('Starting database population...')

        # Create categories
        self.stdout.write('Creating categories...')
        categories_data = [
            {'name': 'Electronics', 'description': 'Electronic devices and gadgets'},
            {'name': 'Clothing', 'description': 'Fashion and apparel'},
            {'name': 'Books', 'description': 'Books and literature'},
            {'name': 'Home & Garden', 'description': 'Home improvement and garden supplies'},
            {'name': 'Sports', 'description': 'Sports equipment and accessories'},
        ]
        
        categories = []
        for cat_data in categories_data:
            category, created = Category.objects.get_or_create(
                name=cat_data['name'],
                defaults={'description': cat_data['description']}
            )
            categories.append(category)
            if created:
                self.stdout.write(f'  Created category: {category.name}')

        # Create products
        self.stdout.write('Creating products...')
        products_data = [
            {'name': 'Wireless Headphones', 'category': 'Electronics', 'price': 79.99, 
             'description': 'High-quality wireless headphones with noise cancellation'},
            {'name': 'Smart Watch', 'category': 'Electronics', 'price': 199.99,
             'description': 'Feature-rich smartwatch with health tracking'},
            {'name': 'Running Shoes', 'category': 'Sports', 'price': 89.99,
             'description': 'Comfortable running shoes for athletes'},
            {'name': 'Yoga Mat', 'category': 'Sports', 'price': 29.99,
             'description': 'Non-slip yoga mat for all fitness levels'},
            {'name': 'Cotton T-Shirt', 'category': 'Clothing', 'price': 19.99,
             'description': 'Comfortable 100% cotton t-shirt'},
            {'name': 'Denim Jeans', 'category': 'Clothing', 'price': 59.99,
             'description': 'Classic denim jeans with modern fit'},
            {'name': 'Python Programming Book', 'category': 'Books', 'price': 39.99,
             'description': 'Comprehensive guide to Python programming'},
            {'name': 'Cookbook', 'category': 'Books', 'price': 24.99,
             'description': 'Delicious recipes for home cooking'},
            {'name': 'Garden Tools Set', 'category': 'Home & Garden', 'price': 49.99,
             'description': 'Complete set of essential garden tools'},
            {'name': 'LED Lamp', 'category': 'Home & Garden', 'price': 34.99,
             'description': 'Energy-efficient LED desk lamp'},
        ]

        products = []
        for prod_data in products_data:
            category = Category.objects.get(name=prod_data['category'])
            product, created = Product.objects.get_or_create(
                name=prod_data['name'],
                defaults={
                    'category': category,
                    'price': Decimal(str(prod_data['price'])),
                    'description': prod_data['description'],
                    'featured': random.choice([True, False])
                }
            )
            products.append(product)
            if created:
                self.stdout.write(f'  Created product: {product.name}')

        # Create test users
        self.stdout.write('Creating test users...')
        test_users = []
        for i in range(1, 4):
            user, created = User.objects.get_or_create(
                email=f'user{i}@example.com',
                defaults={
                    'username': f'user{i}',
                    'phone': f'98412340{i}'
                }
            )
            if created:
                user.set_password('testpass123')
                user.save()
                self.stdout.write(f'  Created user: {user.email}')
            test_users.append(user)

        # Create sample orders
        self.stdout.write('Creating sample orders...')
        statuses = ['pending', 'processing', 'shipped', 'delivered']
        payment_methods = ['khalti', 'cod']
        
        for user in test_users[:2]:  # Create orders for first 2 users
            for i in range(2):
                order, created = Order.objects.get_or_create(
                    user=user,
                    order_number=f'ORD{user.id}{i}TEST',
                    defaults={
                        'status': random.choice(statuses),
                        'payment_method': random.choice(payment_methods),
                        'payment_status': random.choice([True, False]),
                        'shipping_address': f'{i+1} Test Street, Test City',
                        'total_amount': Decimal('0.00')
                    }
                )
                
                if created:
                    # Add 2-3 random products to each order
                    order_products = random.sample(products, random.randint(2, 3))
                    total = Decimal('0.00')
                    
                    for product in order_products:
                        quantity = random.randint(1, 3)
                        OrderItem.objects.create(
                            order=order,
                            product=product,
                            quantity=quantity,
                            price=product.price
                        )
                        total += product.price * quantity
                    
                    order.total_amount = total
                    order.save()
                    self.stdout.write(f'  Created order: {order.order_number}')

        # Create sample reviews
        self.stdout.write('Creating sample reviews...')
        review_comments = [
            'Great product! Highly recommended.',
            'Good quality for the price.',
            'Exceeded my expectations.',
            'Fast delivery and good packaging.',
            'Excellent customer service.',
        ]
        
        for user in test_users:
            # Each user reviews 2-3 random products
            reviewed_products = random.sample(products, random.randint(2, 3))
            for product in reviewed_products:
                review, created = Review.objects.get_or_create(
                    product=product,
                    user=user,
                    defaults={
                        'rating': random.randint(3, 5),
                        'comment': random.choice(review_comments)
                    }
                )
                if created:
                    self.stdout.write(f'  Created review for: {product.name}')

        self.stdout.write(self.style.SUCCESS('\n✅ Database populated successfully!'))
        self.stdout.write('\n📊 Summary:')
        self.stdout.write(f'  Categories: {Category.objects.count()}')
        self.stdout.write(f'  Products: {Product.objects.count()}')
        self.stdout.write(f'  Users: {User.objects.count()}')
        self.stdout.write(f'  Orders: {Order.objects.count()}')
        self.stdout.write(f'  Reviews: {Review.objects.count()}')
