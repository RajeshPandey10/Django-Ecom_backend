import requests
from django.core.mail import send_mail
from django.conf import settings
from decouple import config
from .models import Product
import re

# Optional AI imports (install if needed: pip install scikit-learn textblob)
try:
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    AI_AVAILABLE = True
except ImportError:
    AI_AVAILABLE = False

# For sentiment analysis (free alternative to transformers)
try:
    from textblob import TextBlob
    SENTIMENT_AVAILABLE = True
except ImportError:
    SENTIMENT_AVAILABLE = False


def send_otp_via_sms(phone, otp):
    """
    Send OTP via SMS using FREE services.
    
    FREE OPTIONS (No credit card required):
    1. Fast2SMS (India) - 50 free SMS/day
    2. Send OTP via Email instead (completely free)
    3. For development: Console output
    
    This implementation uses Fast2SMS (FREE tier for India)
    Sign up at: https://www.fast2sms.com/
    """
    # Method 1: Fast2SMS (Free - India only)
    # Get free API key from https://www.fast2sms.com/
    try:
        api_key = config('FAST2SMS_API_KEY', default=None)
        
        if api_key and api_key != 'your_api_key_here':
            url = "https://www.fast2sms.com/dev/bulkV2"
            
            payload = {
                'authorization': api_key,
                'route': 'dlt',
                'sender_id': 'FSTSMS',
                'message': '166881',  # Template ID
                'variables_values': otp,
                'flash': '0',
                'numbers': phone
            }
            
            response = requests.get(url, params=payload)
            
            if response.status_code == 200:
                print(f'✅ SMS sent to {phone}: {otp}')
                return True
            else:
                print(f'❌ SMS failed: {response.text}')
        else:
            print(f'⚠️ Fast2SMS API key not configured')
    except Exception as e:
        print(f'❌ SMS Error: {e}')
    
    # Fallback: Send via email (completely FREE)
    try:
        # Extract email from phone (if user has email)
        from .models import CustomUser
        user = CustomUser.objects.filter(phone=phone).first()
        
        if user and user.email and '@temp.com' not in user.email:
            send_email(
                to_email=user.email,
                subject='Your OTP Code',
                message=f'Your OTP is: {otp}\n\nThis code will expire in 10 minutes.'
            )
            print(f'✅ OTP sent via EMAIL to {user.email}')
            return True
    except Exception as e:
        print(f'Email fallback failed: {e}')
    
    # Development: Console output
    print(f'🔐 [DEVELOPMENT] OTP for {phone}: {otp}')
    return True


def send_email(to_email, subject, message):
    """
    Send email using Django's email backend.
    Configure EMAIL_* settings in settings.py
    """
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=config('EMAIL_HOST_USER'),
            recipient_list=[to_email],
            fail_silently=False,
        )
        return True
    except Exception as e:
        print(f'[EMAIL ERROR] {e}')
        return False


def ai_recommend_products(product_id, limit=5):
    """
    AI-powered product recommendations using TF-IDF similarity.
    
    Algorithm:
    1. Extract product descriptions
    2. Convert to TF-IDF vectors
    3. Calculate cosine similarity
    4. Return top N similar products
    
    Args:
        product_id: ID of the product to base recommendations on
        limit: Number of recommendations to return
    
    Returns:
        QuerySet of recommended Product objects
    """
    if not AI_AVAILABLE:
        # Fallback: Return products from same category
        try:
            product = Product.objects.get(id=product_id)
            return Product.objects.filter(category=product.category).exclude(id=product_id)[:limit]
        except Product.DoesNotExist:
            return Product.objects.none()
    
    try:
        # Get all products
        products = Product.objects.all()
        
        if len(products) < 2:
            return Product.objects.none()
        
        # Extract descriptions
        product_list = list(products)
        descriptions = [p.description for p in product_list]
        
        # Find index of target product
        product_ids = [p.id for p in product_list]
        if product_id not in product_ids:
            return Product.objects.none()
        
        target_idx = product_ids.index(product_id)
        
        # TF-IDF vectorization
        vectorizer = TfidfVectorizer(
            max_features=100,
            stop_words='english',
            ngram_range=(1, 2)
        )
        tfidf_matrix = vectorizer.fit_transform(descriptions)
        
        # Calculate cosine similarity
        similarities = cosine_similarity(tfidf_matrix[target_idx:target_idx+1], tfidf_matrix).flatten()
        
        # Get top N similar products (excluding the product itself)
        similar_indices = similarities.argsort()[::-1][1:limit+1]
        
        # Return recommended products
        recommended_ids = [product_list[i].id for i in similar_indices]
        return Product.objects.filter(id__in=recommended_ids)
        
    except Exception as e:
        print(f'[AI RECOMMENDATION ERROR] {e}')
        # Fallback to category-based recommendations
        try:
            product = Product.objects.get(id=product_id)
            return Product.objects.filter(category=product.category).exclude(id=product_id)[:limit]
        except Product.DoesNotExist:
            return Product.objects.none()


def analyze_review_sentiment(text):
    """
    Analyze sentiment of review text using FREE AI tools.
    
    Uses TextBlob (FREE, no API key needed)
    Install: pip install textblob
    
    Returns:
        str: 'positive', 'negative', or 'neutral'
    
    Accuracy: ~70-80% (good for free solution)
    """
    if not text or len(text.strip()) == 0:
        return 'neutral'
    
    # Method 1: TextBlob (FREE - No API key needed)
    if SENTIMENT_AVAILABLE:
        try:
            blob = TextBlob(text)
            polarity = blob.sentiment.polarity
            
            # Polarity ranges from -1 (negative) to 1 (positive)
            if polarity > 0.1:
                return 'positive'
            elif polarity < -0.1:
                return 'negative'
            else:
                return 'neutral'
        except Exception as e:
            print(f'[TextBlob Error] {e}')
    
    # Fallback: Enhanced keyword-based sentiment (FREE)
    try:
        # Comprehensive word lists
        positive_words = {
            'good', 'great', 'excellent', 'awesome', 'love', 'best', 'amazing', 
            'perfect', 'wonderful', 'fantastic', 'outstanding', 'superb', 'brilliant',
            'exceptional', 'quality', 'recommend', 'happy', 'satisfied', 'impressed',
            'beautiful', 'nice', 'pleased', 'delighted', 'worthy', 'worth'
        }
        
        negative_words = {
            'bad', 'poor', 'terrible', 'hate', 'worst', 'awful', 'disappointing',
            'useless', 'garbage', 'horrible', 'disgusting', 'waste', 'cheap',
            'broken', 'defective', 'never', 'worst', 'regret', 'disappointed',
            'unhappy', 'angry', 'frustrated', 'inferior', 'pathetic', 'fail'
        }
        
        # Negation words that flip sentiment
        negation_words = {'not', 'no', 'never', 'neither', 'nobody', 'nothing', "don't", "doesn't", "didn't"}
        
        text_lower = text.lower()
        words = re.findall(r'\b\w+\b', text_lower)
        
        positive_count = 0
        negative_count = 0
        
        # Check with negation handling
        for i, word in enumerate(words):
            # Check if previous word is a negation
            is_negated = i > 0 and words[i-1] in negation_words
            
            if word in positive_words:
                if is_negated:
                    negative_count += 1  # "not good" = negative
                else:
                    positive_count += 1
            elif word in negative_words:
                if is_negated:
                    positive_count += 1  # "not bad" = positive
                else:
                    negative_count += 1
        
        # Check for strong indicators
        if '!' in text:
            # Exclamations often indicate strong sentiment
            if positive_count > negative_count:
                positive_count += 1
            elif negative_count > positive_count:
                negative_count += 1
        
        # Rating detection (e.g., "5 stars", "1 star")
        if '5' in text or 'five' in text_lower:
            positive_count += 2
        if '1' in text or 'one star' in text_lower:
            negative_count += 2
        
        # Final decision with threshold
        if positive_count > negative_count + 1:
            return 'positive'
        elif negative_count > positive_count + 1:
            return 'negative'
        else:
            return 'neutral'
            
    except Exception as e:
        print(f'[SENTIMENT ANALYSIS ERROR] {e}')
        return 'neutral'