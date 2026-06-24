from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

User = get_user_model()


class SignupTests(APITestCase):
    def setUp(self):
        self.url = reverse("signup")

    def test_signup_creates_user_and_returns_token(self):
        response = self.client.post(
            self.url,
            {"username": "alice", "email": "alice@example.com", "password": "s3curePass!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("token", response.data)
        self.assertEqual(response.data["user"]["username"], "alice")
        self.assertNotIn("password", response.data["user"])
        user = User.objects.get(username="alice")
        self.assertTrue(user.check_password("s3curePass!"))  # stored hashed
        self.assertTrue(Token.objects.filter(user=user).exists())

    def test_signup_rejects_duplicate_username(self):
        User.objects.create_user("alice", "a@example.com", "s3curePass!")
        response = self.client.post(
            self.url,
            {"username": "alice", "email": "other@example.com", "password": "s3curePass!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_signup_rejects_weak_password(self):
        response = self.client.post(
            self.url,
            {"username": "bob", "email": "bob@example.com", "password": "123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)


class LoginLogoutTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", "alice@example.com", "s3curePass!")
        self.login_url = reverse("login")
        self.logout_url = reverse("logout")

    def test_login_returns_token(self):
        response = self.client.post(
            self.login_url, {"username": "alice", "password": "s3curePass!"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("token", response.data)

    def test_login_rejects_bad_password(self):
        response = self.client.post(
            self.login_url, {"username": "alice", "password": "wrong"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_invalidates_token(self):
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.post(self.logout_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Token.objects.filter(user=self.user).exists())
