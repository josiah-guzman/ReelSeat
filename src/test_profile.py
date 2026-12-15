import unittest

from flask import render_template

from app import app


class ProfileTemplateTest(unittest.TestCase):
    def test_displays_populated_mylist_items(self):
        items = [
            {
                "id": 7,
                "title": "The Test Movie",
                "item_type": "Movie",
                "added_date": "Dec 15, 2026",
            }
        ]

        with app.test_request_context("/profile"):
            html = render_template(
                "profile.html",
                user={
                    "name": "Test User",
                    "username": "testuser",
                    "profile_image": None,
                    "bio": "",
                },
                stats={
                    "movies": "1",
                    "reviews": "0",
                    "followers": "0",
                    "following": "0",
                },
                favorites=items,
                activity=items,
                is_current_user=True,
            )

        self.assertIn("The Test Movie", html)
        self.assertIn("Movie &middot; Added Dec 15, 2026", html)
        self.assertIn("Added The Test Movie to MyList", html)
        self.assertNotIn("movie_detail", html)
        self.assertNotIn("poster_url", html)


if __name__ == "__main__":
    unittest.main()
