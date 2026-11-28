from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.seeds.models import SeedEntry
from apps.users.models import UserProfile

from .models import Conversation, Message


class DirectMessagingTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.alice = user_model.objects.create_user(
            username='alice',
            password='test-password-123',
        )
        self.bob = user_model.objects.create_user(
            username='bob',
            password='test-password-123',
        )
        self.eve = user_model.objects.create_user(
            username='eve',
            password='test-password-123',
        )
        self.inbox_url = reverse('messaging:inbox')

    def test_guest_must_sign_in_to_open_inbox(self):
        response = self.client.get(self.inbox_url)

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_user_can_start_conversation_from_compose_form(self):
        self.client.force_login(self.alice)

        response = self.client.post(self.inbox_url, {'recipient': self.bob.username})

        conversation = Conversation.objects.get()
        self.assertRedirects(
            response,
            reverse('messaging:conversation', args=[conversation.pk]),
        )
        self.assertEqual(conversation.user_one, self.alice)
        self.assertEqual(conversation.user_two, self.bob)

    def test_compose_form_accepts_a_username_instead_of_a_user_dropdown(self):
        self.client.force_login(self.alice)

        response = self.client.get(self.inbox_url)

        self.assertEqual(response.context['form']['recipient'].field.widget.input_type, 'text')
        self.assertContains(response, 'placeholder="Enter username"')
        self.assertContains(response, 'for="id_recipient">Username</label>')

    def test_compose_form_rejects_unknown_and_self_usernames(self):
        self.client.force_login(self.alice)

        for username, error in [
            ('missing-member', 'No active member has that username.'),
            (self.alice.username, 'You cannot start a conversation with yourself.'),
        ]:
            with self.subTest(username=username):
                response = self.client.post(self.inbox_url, {'recipient': username})

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, error)
                self.assertFalse(Conversation.objects.exists())

    def test_inbox_shows_profile_picture_and_initial_fallback(self):
        Conversation.objects.create(user_one=self.alice, user_two=self.bob)
        Conversation.objects.create(user_one=self.alice, user_two=self.eve)
        self.client.force_login(self.alice)

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            profile = UserProfile.objects.create(
                user=self.bob,
                profile_picture=SimpleUploadedFile(
                    'bob.png',
                    b'profile image',
                    content_type='image/png',
                ),
            )

            response = self.client.get(self.inbox_url)

            self.assertContains(response, profile.profile_picture.url)
            self.assertContains(response, 'bob profile picture')
            self.assertContains(response, 'aria-hidden="true">E</span>')

    def test_start_link_reuses_conversation_in_either_direction(self):
        self.client.force_login(self.alice)
        first_response = self.client.get(
            reverse('messaging:start', args=[self.bob.pk]),
        )
        conversation = Conversation.objects.get()

        self.client.force_login(self.bob)
        second_response = self.client.get(
            reverse('messaging:start', args=[self.alice.pk]),
        )

        self.assertRedirects(
            first_response,
            reverse('messaging:conversation', args=[conversation.pk]),
        )
        self.assertRedirects(second_response, first_response.url)
        self.assertEqual(Conversation.objects.count(), 1)

    def test_seed_detail_links_to_message_the_post_owner(self):
        entry = SeedEntry.objects.create(
            user=self.bob,
            name='Apple seeds',
            kind=SeedEntry.Kind.HAVE,
            offer_type=SeedEntry.OfferType.FREE,
        )
        self.client.force_login(self.alice)

        response = self.client.get(reverse('seeds:detail', args=[entry.pk]))

        self.assertContains(
            response,
            reverse('messaging:start', args=[self.bob.pk]),
        )
        self.assertContains(response, 'Message bob')

    def test_user_cannot_message_self_or_access_another_pair(self):
        self.client.force_login(self.alice)

        self.assertEqual(
            self.client.get(reverse('messaging:start', args=[self.alice.pk])).status_code,
            404,
        )
        conversation = Conversation.objects.create(
            user_one=self.alice,
            user_two=self.bob,
        )
        response = self.client.get(
            reverse('messaging:conversation', args=[conversation.pk]),
        )
        self.assertEqual(response.status_code, 200)

        self.client.force_login(self.eve)
        self.assertEqual(
            self.client.get(
                reverse('messaging:conversation', args=[conversation.pk]),
            ).status_code,
            404,
        )

    def test_messages_are_sent_and_new_messages_are_returned_as_json(self):
        conversation = Conversation.objects.create(
            user_one=self.alice,
            user_two=self.bob,
        )
        self.client.force_login(self.alice)
        response = self.client.post(
            reverse('messaging:conversation', args=[conversation.pk]),
            {'content': 'Hello, Bob!'},
            HTTP_ACCEPT='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['content'], 'Hello, Bob!')
        message = Message.objects.get()
        self.assertEqual(message.sender, self.alice)
        self.assertEqual(message.recipient, self.bob)

        self.client.force_login(self.bob)
        updates = self.client.get(
            reverse('messaging:updates', args=[conversation.pk]),
            {'after': 0},
        )
        self.assertEqual(updates.status_code, 200)
        self.assertEqual(updates.json()['messages'][0]['content'], 'Hello, Bob!')
        message.refresh_from_db()
        self.assertIsNotNone(message.read_at)

    def test_unread_messages_are_counted_and_marked_read_when_opened(self):
        conversation = Conversation.objects.create(
            user_one=self.alice,
            user_two=self.bob,
        )
        message = Message.objects.create(
            conversation=conversation,
            sender=self.alice,
            recipient=self.bob,
            content='Please check this seed.',
        )
        self.client.force_login(self.bob)

        inbox_response = self.client.get(self.inbox_url)
        self.assertEqual(inbox_response.context['unread_direct_message_count'], 1)
        self.assertContains(inbox_response, 'Please check this seed.')

        self.client.get(reverse('messaging:conversation', args=[conversation.pk]))
        message.refresh_from_db()
        self.assertIsNotNone(message.read_at)

        updated_inbox = self.client.get(self.inbox_url)
        self.assertEqual(updated_inbox.context['unread_direct_message_count'], 0)

    def test_empty_messages_are_rejected(self):
        conversation = Conversation.objects.create(
            user_one=self.alice,
            user_two=self.bob,
        )
        self.client.force_login(self.alice)

        response = self.client.post(
            reverse('messaging:conversation', args=[conversation.pk]),
            {'content': '   '},
            HTTP_ACCEPT='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Message.objects.exists())
