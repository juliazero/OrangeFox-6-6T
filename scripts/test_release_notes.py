import unittest
from generate_release_notes import previous_tag, render, INSTALL

class ReleaseNotesTest(unittest.TestCase):
    def test_patch(self):
        self.assertEqual(previous_tag("v1.0.2", ["v1.0.0", "v1.0.1", "v1.1.0"]), "v1.0.1")

    def test_numeric(self):
        self.assertEqual(previous_tag("v1.11.0", ["v1.9.9", "v1.10.2"]), "v1.10.2")

    def test_stable_includes_preview_changes(self):
        self.assertEqual(previous_tag("v1.1.0", ["v1.0.1", "v1.1.0-beta.2"]), "v1.0.1")

    def test_preview(self):
        self.assertEqual(previous_tag("v1.1.0-beta.3", ["v1.0.1", "v1.1.0-beta.2"]), "v1.1.0-beta.2")

    def test_first_stable(self):
        self.assertEqual(previous_tag("v1.0.0", ["v1.0.0-beta.2"]), "v1.0.0-beta.2")

    def test_no_tags(self):
        self.assertIsNone(previous_tag("v1.0.0", ["other", "v1.0.0", "v9.0.0"]))

    def test_render(self):
        self.assertEqual(render(["Fix sideload", "Fix sideload", "Improve progress"]),
                         "### Changelog\n\n- Fix sideload\n- Improve progress\n\n" + INSTALL + "\n")

    def test_empty(self):
        self.assertIn("No code changes", render([]))

if __name__ == "__main__":
    unittest.main()