from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, F, Max, OuterRef, Q, Subquery
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .forms import MessageForm, NewConversationForm
from .models import Conversation, Message


def _conversation_for_user(request, pk):
    return get_object_or_404(
        Conversation.objects.filter(
            Q(user_one=request.user) | Q(user_two=request.user),
        ),
        pk=pk,
    )


def _get_or_create_conversation(first_user, second_user):
    user_one, user_two = sorted((first_user, second_user), key=lambda user: user.pk)
    return Conversation.objects.get_or_create(
        user_one=user_one,
        user_two=user_two,
    )[0]


@login_required(login_url='login')
def inbox(request):
    form = NewConversationForm(request.POST or None, user=request.user)
    if request.method == 'POST' and form.is_valid():
        conversation = _get_or_create_conversation(
            request.user,
            form.cleaned_data['recipient'],
        )
        return redirect('messaging:conversation', pk=conversation.pk)

    latest_messages = Message.objects.filter(
        conversation_id=OuterRef('pk'),
    ).order_by('-created_at', '-pk')
    conversations = (
        Conversation.objects.filter(
            Q(user_one=request.user) | Q(user_two=request.user),
        )
        .select_related(
            'user_one__profile',
            'user_two__profile',
        )
        .annotate(
            latest_message=Subquery(latest_messages.values('content')[:1]),
            latest_message_at=Max('messages__created_at'),
            unread_count=Count(
                'messages',
                filter=Q(
                    messages__recipient=request.user,
                    messages__read_at__isnull=True,
                ),
            ),
        )
        .order_by(F('latest_message_at').desc(nulls_last=True), '-updated_at', '-pk')
    )
    for item in conversations:
        item.other_user = (
            item.user_two if item.user_one_id == request.user.pk else item.user_one
        )
        profile = getattr(item.other_user, 'profile', None)
        item.other_profile_picture = profile.profile_picture if profile else None
    return render(request, 'messaging/inbox.html', {
        'form': form,
        'conversations': conversations,
    })


@login_required(login_url='login')
def start_conversation(request, user_id):
    recipient = get_object_or_404(get_user_model(), pk=user_id, is_active=True)
    if recipient.pk == request.user.pk:
        raise Http404
    conversation = _get_or_create_conversation(request.user, recipient)
    return redirect('messaging:conversation', pk=conversation.pk)


@login_required(login_url='login')
def conversation(request, pk):
    conversation = _conversation_for_user(request, pk)
    if request.method == 'POST':
        form = MessageForm(request.POST)
        if form.is_valid():
            recipient = conversation.other_participant(request.user)
            message = form.save(commit=False)
            message.conversation = conversation
            message.sender = request.user
            message.recipient = recipient
            with transaction.atomic():
                message.save()
                Conversation.objects.filter(pk=conversation.pk).update(
                    updated_at=timezone.now(),
                )
            if request.headers.get('Accept') == 'application/json':
                return JsonResponse({
                    'id': message.pk,
                    'sender': request.user.username,
                    'content': message.content,
                    'created_at': message.created_at.isoformat(),
                    'is_mine': True,
                })
            return redirect('messaging:conversation', pk=conversation.pk)
        if request.headers.get('Accept') == 'application/json':
            return JsonResponse({'errors': form.errors.get_json_data()}, status=400)
    else:
        form = MessageForm()

    Message.objects.filter(
        conversation=conversation,
        recipient=request.user,
        read_at__isnull=True,
    ).update(read_at=timezone.now())
    messages = list(
        conversation.messages.select_related('sender')
        .order_by('-created_at', '-pk')[:100]
    )
    messages.reverse()
    last_message_id = messages[-1].pk if messages else 0
    return render(request, 'messaging/conversation.html', {
        'conversation': conversation,
        'other_user': conversation.other_participant(request.user),
        'messages': messages,
        'last_message_id': last_message_id,
        'form': form,
    })


@login_required(login_url='login')
@require_GET
def conversation_updates(request, pk):
    conversation = _conversation_for_user(request, pk)
    try:
        after_id = max(int(request.GET.get('after', '0')), 0)
    except ValueError:
        return JsonResponse({'error': 'Invalid message cursor.'}, status=400)

    Message.objects.filter(
        conversation=conversation,
        recipient=request.user,
        read_at__isnull=True,
    ).update(read_at=timezone.now())
    new_messages = conversation.messages.filter(pk__gt=after_id).select_related(
        'sender',
    ).order_by('pk')[:100]
    return JsonResponse({
        'messages': [
            {
                'id': message.pk,
                'sender': message.sender.username,
                'content': message.content,
                'created_at': message.created_at.isoformat(),
                'is_mine': message.sender_id == request.user.pk,
            }
            for message in new_messages
        ],
    })
