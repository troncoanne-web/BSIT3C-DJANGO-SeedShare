from .models import Message


def unread_direct_message_count(request):
    count = 0
    if request.user.is_authenticated:
        count = Message.objects.filter(
            recipient=request.user,
            read_at__isnull=True,
        ).count()
    return {'unread_direct_message_count': count}
