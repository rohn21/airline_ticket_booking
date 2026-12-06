from tests.base import BaseTestCase
from accounts.models import User, Profile


class UserModelTests(BaseTestCase):
    """
    Unit tests for custom User model, UserManager, and AllUserManager.
    """

    def test_create_user_email_required(self):
        """A-M-01: UserManager.create_user with empty email raises ValueError."""
        with self.assertRaises(ValueError):
            User.objects.create_user(email="", password="Password123!")

    def test_create_user_email_normalized(self):
        """A-M-02: User email is normalized to lowercase domain."""
        user = User.objects.create_user(email="TestUser@EXAMPLE.COM", password="Password123!")
        self.assertEqual(user.email, "TestUser@example.com")

    def test_create_superuser_flags(self):
        """A-M-03: Superuser creation sets is_staff=True and is_superuser=True."""
        admin = User.objects.create_superuser(
            email="admin@example.com",
            password="AdminPassword123!",
        )
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_active)

    def test_user_manager_excludes_deleted(self):
        """A-M-04: Default manager User.objects filters out soft-deleted users."""
        user = self.create_user(email="todelete@example.com")
        self.assertEqual(User.objects.filter(email="todelete@example.com").count(), 1)

        user.delete()
        self.assertEqual(User.objects.filter(email="todelete@example.com").count(), 0)

    def test_all_objects_includes_deleted(self):
        """A-M-05: User.all_objects returns soft-deleted users."""
        user = self.create_user(email="todelete2@example.com")
        user.delete()
        self.assertEqual(User.all_objects.filter(email="todelete2@example.com").count(), 1)

    def test_user_str(self):
        """Verify User.__str__ returns email."""
        user = self.create_user(email="stringtest@example.com")
        self.assertEqual(str(user), "stringtest@example.com")

    def test_profile_str(self):
        """A-M-06: Profile.__str__ returns 'First Last (email)'."""
        user = self.create_user(email="profiletest@example.com")
        profile = user.profile
        profile.first_name = "John"
        profile.last_name = "Doe"
        profile.save()
        self.assertEqual(str(profile), "John Doe (profiletest@example.com)")
