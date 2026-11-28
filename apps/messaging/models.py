from django.conf import settings
from django.db import models
from django.db.models import Q


class Conversation(models.Model):
    user_one = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='conversations_as_user_one',
        on_delete=models.CASCADE,
    )
    user_two = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='conversations_as_user_two',
        on_delete=models.CASCADE,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['user_one', 'user_two'],
                name='unique_messaging_conversation_pair',
            ),
            models.CheckConstraint(
                check=~Q(user_one=models.F('user_two')),
                name='messaging_conversation_users_differ',
            ),
        ]

    def __str__(self):
        return f'Conversation {self.pk}'

    def other_participant(self, user):
        if user.pk == self.user_one_id:
            return self.user_two
        if user.pk == self.user_two_id:
            return self.user_one
        raise ValueError('The user is not a participant in this conversation.')


class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        related_name='messages',
        on_delete=models.CASCADE,
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='sent_direct_messages',
        on_delete=models.CASCADE,
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name='received_direct_messages',
        on_delete=models.CASCADE,
    )
    content = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['created_at', 'pk']
        indexes = [
            models.Index(fields=['conversation', 'id'], name='msg_conv_id_idx'),
            models.Index(fields=['recipient', 'read_at'], name='msg_rcpt_read_idx'),
        ]

    def __str__(self):
        return f'Message from {self.sender} to {self.recipient}'
