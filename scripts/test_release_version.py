"""Version selection regression tests, without GitHub API calls."""
import unittest
from release_version import Release, next_version


class ReleaseVersionTest(unittest.TestCase):
    def test_numeric_order(self):
        tags = ["v1.9.9", "v1.10.2", "v1.2.99", "v2.0.0-beta.2", "unrelated"]
        self.assertEqual(next_version("patch", "", tags), "1.10.3")
        self.assertEqual(next_version("minor", "", tags), "1.11.0")
        self.assertEqual(next_version("major", "", tags), "2.0.0")

    def test_initial_release(self):
        tags = ["v1.0.0-beta.1", "v1.0.0-beta.2"]
        self.assertEqual(next_version("patch", "", tags), "1.0.0")
        self.assertEqual(next_version("minor", "", tags), "1.1.0")
        self.assertEqual(next_version("major", "", tags), "2.0.0")
        self.assertEqual(next_version("patch", "", []), "1.0.0")

    def test_existing_draft_reservation(self):
        self.assertEqual(next_version("patch", "", ["v1.0.0", "v1.0.1"]), "1.0.2")

    def test_manual(self):
        self.assertEqual(next_version("manual", "1.2.3-rc.2", []), "1.2.3-rc.2")
        for value in ("", "v1.0.0", "1.02.0", "1.2.3;exit"):
            with self.assertRaises(ValueError):
                next_version("manual", value, [])

    def test_metadata(self):
        release = Release("1.2.3")
        self.assertEqual(release.zip_name, "OrangeFox-R12.0-v1.2.3-OP6xT.zip")
        self.assertEqual(release.image_name("4.19"), "OrangeFox-R12.0-v1.2.3-OP6xT-4.19.img")
        self.assertLess(Release("1.2.3-beta.2").version_code, release.version_code)
        self.assertLess(release.version_code, Release("1.2.4-alpha.1").version_code)
        self.assertEqual(release.manager_name, "OrangeFox R12.0 Installer v1.2.3")
        self.assertEqual(release.manager_author, "juliazero for OnePlus 6 / 6T")
        self.assertEqual(len(release.banner), 4)
        self.assertEqual(release.banner[0], release.banner[-1])
        self.assertEqual(release.banner[1:3],
                         (release.manager_name, "by juliazero for OnePlus 6 / 6T"))
        self.assertEqual(len(release.banner[0]), max(map(len, release.banner[1:3])) + 2)


if __name__ == "__main__":
    unittest.main()
