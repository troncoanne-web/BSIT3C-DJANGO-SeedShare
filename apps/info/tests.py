from django.test import TestCase


class InfoSectionAvailabilityTests(TestCase):
    def test_info_section_is_not_available_on_the_website(self):
        response = self.client.get('/info/')

        self.assertEqual(response.status_code, 404)
