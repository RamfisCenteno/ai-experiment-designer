import unittest

from experiment_designer.auth.pkce import (
    generate_code_verifier,
    generate_code_challenge,
)


class TestPKCE(unittest.TestCase):

    def test_known_challenge(self):
        verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"

        expected = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"

        self.assertEqual(
            generate_code_challenge(verifier),
            expected,
        )

    def test_verifier_length(self):
        verifier = generate_code_verifier()

        self.assertTrue(43 <= len(verifier) <= 128)

    def test_verifier_randomness(self):
        verifier1 = generate_code_verifier()
        verifier2 = generate_code_verifier()

        self.assertNotEqual(verifier1, verifier2)