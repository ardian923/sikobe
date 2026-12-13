import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from obe.models import AIConfiguration


class AIConfigurationTests(TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"OBE_AI_ENCRYPTION_KEY": Fernet.generate_key().decode()})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.user = get_user_model().objects.create_user(username="alice", password="password")
        self.other = get_user_model().objects.create_user(username="bob", password="password")
        self.url = reverse("obe:ai_settings")

    def test_auth_and_isolation(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(self.user)
        self.client.post(self.url, {"provider": "openai", "model": "gpt-4o-mini", "api_key": "secret-alice"})
        obj = AIConfiguration.objects.get(user=self.user)
        self.assertNotIn("secret-alice", obj.encrypted_api_key)
        self.assertEqual(obj.get_api_key(self.user), "secret-alice")
        with self.assertRaises(PermissionDenied):
            obj.get_api_key(self.other)
        self.client.force_login(self.other)
        response = self.client.get(self.url)
        self.assertNotContains(response, "secret-alice")
        self.assertNotContains(response, "secret-alice")
        with self.assertRaises(IntegrityError), transaction.atomic():
            AIConfiguration.objects.create(user=self.user, provider="x", model="x")

    def test_key_never_rendered_and_blank_preserves(self):
        self.client.force_login(self.user)
        self.client.post(self.url, {"provider": "openai", "model": "gpt-4o-mini", "api_key": "secret"})
        obj = AIConfiguration.objects.get(user=self.user)
        ciphertext = obj.encrypted_api_key
        self.assertNotContains(self.client.get(self.url), "secret")
        response = self.client.post(self.url, {"provider": "openai", "model": "", "api_key": "new-secret"})
        self.assertNotContains(response, "new-secret")
        self.client.post(self.url, {"provider": "openai", "model": "gpt-4o-mini", "api_key": ""})
        obj.refresh_from_db()
        self.assertEqual(obj.encrypted_api_key, ciphertext)
        self.assertEqual(obj.model, "gpt-4o-mini")

    def test_fail_closed(self):
        self.client.force_login(self.user)
        for key in ("", "invalid"):
            with patch.dict(os.environ, {"OBE_AI_ENCRYPTION_KEY": key}):
                response = self.client.post(self.url, {"provider": "openai", "model": "gpt-4o-mini", "api_key": "secret"})
                self.assertContains(response, "Konfigurasi enkripsi AI server bermasalah")
                self.assertFalse(AIConfiguration.objects.exists())
        self.client.post(self.url, {"provider": "openai", "model": "gpt-4o-mini", "api_key": "secret"})
        obj = AIConfiguration.objects.get(user=self.user)
        with patch.dict(os.environ, {"OBE_AI_ENCRYPTION_KEY": Fernet.generate_key().decode()}):
            with self.assertRaises(ImproperlyConfigured):
                obj.get_api_key(self.user)
            self.client.post(self.url, {"provider": "openai", "model": "gpt-4o-mini", "api_key": ""})
        obj.refresh_from_db()
        self.assertEqual(obj.model, "gpt-4o-mini")

    def test_classai_configuration(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, {'provider': 'classai', 'model': 'deepseek-v4.1-flash', 'api_key': 'classai-secret'})
        self.assertEqual(response.status_code, 302)
        obj = AIConfiguration.objects.get(user=self.user)
        self.assertEqual(obj.provider, 'classai')
        self.assertEqual(obj.get_api_key(self.user), 'classai-secret')
        self.assertNotContains(self.client.get(self.url), 'classai-secret')
        response = self.client.post(self.url, {'provider': 'classai', 'model': 'gpt-4o-mini', 'api_key': ''})
        self.assertContains(response, 'Model tidak sesuai penyedia.')
