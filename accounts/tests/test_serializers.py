from django.test import RequestFactory
from tests.base import BaseTestCase
from accounts.models import User, Profile
from accounts.serializers import CustomRegisterSerializer, ProfileSerializer, UserSerializer


class AccountSerializerTests(BaseTestCase):
    """
    Tests for CustomRegisterSerializer, ProfileSerializer, and UserSerializer.
    """

    def setUp(self):
        self.factory = RequestFactory()

    def test_custom_register_serializer_cleaned_data(self):
        """A-SR-01: CustomRegisterSerializer properly parses first_name and last_name."""
        data = {
            "email": "regserializer@example.com",
            "password1": "SecurePass123!",
            "password2": "SecurePass123!",
            "first_name": "Jane",
            "last_name": "Smith",
        }
        serializer = CustomRegisterSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        cleaned_data = serializer.get_cleaned_data()

        self.assertEqual(cleaned_data["email"], "regserializer@example.com")
        self.assertEqual(cleaned_data["first_name"], "Jane")
        self.assertEqual(cleaned_data["last_name"], "Smith")
        self.assertEqual(cleaned_data["username"], "regserializer@example.com")

    def test_profile_serializer_nested_user(self):
        """A-SR-02: ProfileSerializer includes nested user fields."""
        user = self.create_user(email="nestuser@example.com")
        profile = user.profile
        profile.first_name = "Jane"
        profile.last_name = "Doe"
        profile.phone_number = "+919876543210"
        profile.save()

        serializer = ProfileSerializer(instance=profile)
        data = serializer.data

        self.assertEqual(data["first_name"], "Jane")
        self.assertEqual(data["last_name"], "Doe")
        self.assertEqual(data["phone_number"], "+919876543210")
        self.assertIn("user", data)
        self.assertEqual(data["user"]["email"], "nestuser@example.com")
        self.assertEqual(data["user"]["id"], str(user.id))

    def test_user_serializer_read_only_fields(self):
        """Verify UserSerializer read-only fields."""
        user = self.create_user(email="readonly@example.com")
        serializer = UserSerializer(instance=user)
        self.assertEqual(serializer.data["email"], "readonly@example.com")
        self.assertTrue(serializer.data["is_active"])
