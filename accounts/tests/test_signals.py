from unittest.mock import MagicMock
from tests.base import BaseTestCase
from accounts.models import User, Profile
from accounts.signals import update_email_verified_status


class AccountSignalTests(BaseTestCase):
    """
    Tests for post_save and email_confirmed signals in accounts app.
    """

    def test_profile_auto_created_on_user_save(self):
        """A-S-01: Profile is automatically created when a new User is created."""
        user = User.objects.create_user(
            email="signaluser@example.com",
            password="Password123!",
        )
        self.assertTrue(hasattr(user, "profile"))
        self.assertIsInstance(user.profile, Profile)
        self.assertEqual(user.profile.user, user)

    def test_profile_not_duplicated_on_user_update(self):
        """A-S-02: Updating an existing User does not create a duplicate Profile."""
        user = User.objects.create_user(
            email="signaluser2@example.com",
            password="Password123!",
        )
        profile_id = user.profile.id
        self.assertEqual(Profile.objects.filter(user=user).count(), 1)

        user.is_staff = True
        user.save()

        user.refresh_from_db()
        self.assertEqual(Profile.objects.filter(user=user).count(), 1)
        self.assertEqual(user.profile.id, profile_id)

    def test_email_confirmed_signal_updates_verified_status(self):
        """Verify email_confirmed signal sets is_email_verified=True."""
        user = self.create_user(email="unverified@example.com")
        self.assertFalse(user.is_email_verified)

        mock_email_address = MagicMock()
        mock_email_address.user = user

        update_email_verified_status(
            sender=None,
            request=None,
            email_address=mock_email_address,
        )

        user.refresh_from_db()
        self.assertTrue(user.is_email_verified)
