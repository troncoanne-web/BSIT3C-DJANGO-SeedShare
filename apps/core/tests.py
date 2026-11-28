from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.messaging.models import Conversation, Message
from apps.seeds.models import SeedEntry, SeedOrder, SeedTradeRequest


class HomeViewTests(TestCase):
    def test_home_renders_for_authenticated_user(self):
        user = get_user_model().objects.create_user(username='admin', password='secret1234')

        self.client.force_login(user)
        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'home.html')

    def test_home_requires_login(self):
        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 302)

    def test_dashboard_shows_recent_posts_requests_and_unread_messages(self):
        user_model = get_user_model()
        farmer = user_model.objects.create_user(username='farmer', password='secret1234')
        buyer = user_model.objects.create_user(username='buyer', password='secret1234')
        other_farmer = user_model.objects.create_user(
            username='other-farmer',
            password='secret1234',
        )
        sale_post = SeedEntry.objects.create(
            user=farmer,
            name='Apple seeds',
            kind=SeedEntry.Kind.HAVE,
            offer_type=SeedEntry.OfferType.SALE,
            price='10.00',
            per_unit_price='10.00',
            quantity=1,
            unit='packet',
        )
        trade_post = SeedEntry.objects.create(
            user=farmer,
            name='Tomato seeds',
            kind=SeedEntry.Kind.HAVE,
            offer_type=SeedEntry.OfferType.TRADE,
            trade_for='Pepper seeds',
            quantity=2,
            unit='packet',
        )
        SeedOrder.objects.create(
            entry=sale_post,
            buyer=buyer,
            quantity=1,
            delivery_address='Private delivery address',
            total_price='10.00',
        )
        SeedTradeRequest.objects.create(
            entry=trade_post,
            requester=buyer,
            quantity=1,
            offer_description='Pepper seeds',
        )
        conversation, _ = Conversation.objects.get_or_create(
            user_one=min((farmer, buyer), key=lambda item: item.pk),
            user_two=max((farmer, buyer), key=lambda item: item.pk),
        )
        Message.objects.create(
            conversation=conversation,
            sender=buyer,
            recipient=farmer,
            content='Is this still available?',
        )
        other_post = SeedEntry.objects.create(
            user=other_farmer,
            name='Other farmer post',
            kind=SeedEntry.Kind.HAVE,
            offer_type=SeedEntry.OfferType.SALE,
            price='5.00',
            per_unit_price='5.00',
            quantity=1,
            unit='packet',
        )
        SeedOrder.objects.create(
            entry=other_post,
            buyer=buyer,
            quantity=1,
            delivery_address='Another private address',
            total_price='5.00',
        )

        self.client.force_login(farmer)
        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Apple seeds')
        self.assertContains(response, 'Tomato seeds')
        self.assertContains(response, 'Unread messages')
        self.assertContains(response, 'Is this still available?')
        self.assertContains(response, reverse('messaging:start', args=[buyer.pk]))
        self.assertEqual(response.context['pending_seed_request_count'], 2)
        self.assertEqual(len(response.context['incoming_orders']), 1)
        self.assertEqual(len(response.context['incoming_trades']), 1)
        self.assertEqual(len(response.context['unread_messages']), 1)
        self.assertNotContains(response, 'Private delivery address')
        self.assertNotContains(response, 'Another private address')


class LoginRedirectTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='login-user',
            password='test-password-123',
        )

    def test_login_returns_user_to_requested_page(self):
        next_url = reverse('seeds:list')
        response = self.client.post(
            f'{reverse("login")}?next={next_url}',
            {'username': self.user.username, 'password': 'test-password-123'},
        )

        self.assertRedirects(response, next_url)

    def test_login_rejects_external_next_url(self):
        response = self.client.post(
            f'{reverse("login")}?next=https://example.com/',
            {'username': self.user.username, 'password': 'test-password-123'},
        )

        self.assertRedirects(response, reverse('dashboard'))

    def test_site_root_opens_login_and_guest_can_browse_seeds(self):
        response = self.client.get(reverse('site_home'))

        self.assertRedirects(response, reverse('login'))
        login_response = self.client.get(reverse('login'))
        self.assertContains(login_response, f'href="{reverse("seeds:list")}"')
        self.assertEqual(self.client.get(reverse('seeds:list')).status_code, 200)

    def test_logout_returns_user_to_login_page(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('logout'))

        self.assertRedirects(response, reverse('login'))

    def test_login_and_registration_pages_include_background_slideshow(self):
        image_names = [
            'b78f9e949b08ca95020fd69bdec1556f.jpg',
            '64f70fe869467c66abbad2869f0c8a65.jpg',
            '1bd60d3b734e3ef3861e35958427796b.jpg',
        ]

        for url in [reverse('login'), reverse('register')]:
            response = self.client.get(url)

            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'auth-background.css')
            self.assertContains(response, 'auth-background.js')
            for image_name in image_names:
                self.assertContains(response, f'/media/background/{image_name}')

        self.assertContains(response, 'class="fw-bold fs-1 text-white"')
        self.assertContains(response, 'class="text-center text-white fw-bold mt-3"')
        self.assertContains(response, 'class="text-white fw-bold text-decoration-underline"')

    def test_login_page_has_seedshare_intro_and_guest_option(self):
        response = self.client.get(reverse('login'))

        self.assertContains(response, 'auth-login-grid')
        self.assertContains(response, 'auth-login-brand-mark')
        self.assertContains(response, 'Community Seed Exchange')
        self.assertContains(response, '<h1 id="login-intro-title">SeedShare</h1>', html=True)
        self.assertContains(response, 'Discover seeds shared by your community')
        self.assertContains(response, 'Browse as guest')
        self.assertContains(response, 'Create an account')


class ProfileSettingsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='farmer',
            password='test-password-123',
        )
        self.url = reverse('profile_settings')
        self.client.force_login(self.user)

    def test_profile_settings_requires_login(self):
        self.client.logout()

        response = self.client.get(self.url)

        self.assertRedirects(response, f'{reverse("login")}?next={self.url}')

    def test_user_can_change_own_username(self):
        response = self.client.post(self.url, {'username': 'new-farmer'})

        self.assertRedirects(response, self.url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'new-farmer')

    def test_user_cannot_change_to_an_existing_username(self):
        get_user_model().objects.create_user(username='taken-name', password='password123')

        response = self.client.post(self.url, {'username': 'taken-name'})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'That username is already taken.')
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'farmer')

    def test_user_can_upload_a_profile_picture(self):
        image_buffer = BytesIO()
        Image.new('RGB', (1, 1), color='red').save(image_buffer, format='PNG')
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(self.url, {
                'username': 'farmer',
                'profile_picture': SimpleUploadedFile(
                    'avatar.png',
                    image_buffer.getvalue(),
                    content_type='image/png',
                ),
            })

            self.assertRedirects(response, self.url)
            profile = self.user.profile
            self.assertTrue(profile.profile_picture.name.startswith('profile_pictures/'))
            self.assertTrue(profile.profile_picture.storage.exists(profile.profile_picture.name))
            board_response = self.client.get(reverse('seeds:list'))
            self.assertContains(board_response, 'dh-avatar-image')
            self.assertContains(board_response, profile.profile_picture.url)
