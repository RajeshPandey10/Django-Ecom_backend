from celery import shared_task
from .utils import send_email, analyze_review_sentiment
from .models import Review

@shared_task
def process_review_sentiment(review_id):
    """Async sentiment analysis."""
    review = Review.objects.get(id=review_id)
    sentiment = analyze_review_sentiment(review.text)
    # Save sentiment to model if added field

@shared_task
def send_order_confirmation(order_id):
    """Async email."""
    order = Order.objects.get(id=order_id)
    send_email('Order Confirmed', f'Order {order.id} details...', order.user.email)