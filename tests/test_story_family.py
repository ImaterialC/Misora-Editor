"""Story CLI narrative family naming and source discovery conventions."""
import unittest

from core.story_family import ADV, LIPSYNC, MOVIE, family_for


class StoryFamilyTests(unittest.TestCase):
    def test_adv_names(self):
        self.assertIs(family_for("1001001"), ADV)
        self.assertEqual(ADV.filename("1001001"), "storydata_1001001.unity3d")
        self.assertEqual(ADV.source_names("1001001"),
                         ("storydata_1001001.unity3d", "1001001.unity3d"))

    def test_movie_names(self):
        self.assertIs(family_for("movie_900672401"), MOVIE)
        self.assertEqual(MOVIE.source_names("movie_900672401"),
                         ("storydata_movie_900672401.unity3d", "movie_900672401.unity3d"))
        self.assertEqual(MOVIE.key("storydata_movie_900672401.unity3d"), "movie_900672401")

    def test_lipsync_names(self):
        for sid in ("love_1812", "shiori_1234", "gacha_1234"):
            with self.subTest(sid=sid):
                self.assertIs(family_for(sid), LIPSYNC)
                self.assertEqual(LIPSYNC.key(LIPSYNC.filename(sid)), sid)
        self.assertIsNone(LIPSYNC.key("lipsyncothers_lipsync_home_1234.unity3d"))


if __name__ == "__main__":
    unittest.main()
