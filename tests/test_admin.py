from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from taggit.models import Tag, TaggedItem

from .models import Food


class AdminTest(TestCase):
    def setUp(self):
        super().setUp()
        self.apple = Food.objects.create(name="apple")
        self.apple.tags.add("Red", "red")
        self.pear = Food.objects.create(name="pear")
        self.pear.tags.add("red", "RED")
        self.peach = Food.objects.create(name="peach")
        self.peach.tags.add("red", "Yellow")

        user = User.objects.create_superuser(
            username="admin", email="admin@mailinator.com", password="password"
        )
        self.client.force_login(user)

    def test_get_changelist(self):
        response = self.client.get(reverse("admin:tests_food_changelist"))
        self.assertEqual(response.status_code, 200)

    def test_get_add(self):
        response = self.client.get(reverse("admin:tests_food_add"))
        self.assertEqual(response.status_code, 200)

    def test_get_history(self):
        response = self.client.get(
            reverse("admin:tests_food_history", args=(self.apple.pk,))
        )
        self.assertEqual(response.status_code, 200)

    def test_get_delete(self):
        response = self.client.get(
            reverse("admin:tests_food_delete", args=(self.apple.pk,))
        )
        self.assertEqual(response.status_code, 200)

    def test_get_change(self):
        response = self.client.get(
            reverse("admin:tests_food_change", args=(self.apple.pk,))
        )
        self.assertEqual(response.status_code, 200)

    def select_for_merge(self, tags):
        """Run the merge action on the tags, as the changelist does."""
        response = self.client.post(
            reverse("admin:taggit_tag_changelist"),
            data={
                "action": "render_tag_form",
                "_selected_action": [tag.pk for tag in tags],
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_tag_merging(self):
        """The chosen tag, selected too, keeps its items and gets the rest."""
        response = self.client.get(reverse("admin:taggit_tag_changelist"))

        # merging red and RED into Red, which is selected as well; tags are
        # found by exact name here, as the database may ignore case
        tags = {tag.name: tag for tag in Tag.objects.all()}
        target = tags["Red"]
        pks_to_select = [tags["red"].pk, tags["RED"].pk, target.pk]
        response = self.client.post(
            reverse("admin:taggit_tag_changelist"),
            data={"action": "render_tag_form", "_selected_action": pks_to_select},
        )
        # we're redirecting
        self.assertEqual(response.status_code, 302)
        # make sure what we expected got into the session keys
        assert "selected_tag_ids" in self.client.session.keys()
        self.assertEqual(
            self.client.session["selected_tag_ids"], ",".join(map(str, pks_to_select))
        )

        # let's do the actual merge operation, choosing the target by id
        response = self.client.post(
            reverse("admin:taggit_tag_merge_tags"), {"target_tag": target.pk}
        )
        self.assertEqual(response.status_code, 302)

        # time to check the result of the merges
        self.assertSetEqual({tag.name for tag in self.apple.tags.all()}, {"Red"})
        self.assertSetEqual({tag.name for tag in self.pear.tags.all()}, {"Red"})
        self.assertSetEqual(
            {tag.name for tag in self.peach.tags.all()}, {"Yellow", "Red"}
        )
        self.assertEqual(TaggedItem.objects.filter(tag=target).count(), 3)

    def test_tag_merging_duplicate_names(self):
        """Tags with one name are told apart by slug and chosen by id."""
        # names are not unique: two tags share the name, only the slug differs
        first = Tag.objects.create(name="time travel")
        second = Tag.objects.create(name="time travel")
        variant = Tag.objects.create(name="Time Travel")
        self.apple.tags.add(first)
        self.pear.tags.add(second)
        self.peach.tags.add(first, variant)
        tag_count = Tag.objects.count()
        self.select_for_merge([first, second, variant])

        response = self.client.get(reverse("admin:taggit_tag_merge_tags"))
        self.assertContains(response, f"time travel ({first.slug})")
        self.assertContains(response, f"time travel ({second.slug})")

        response = self.client.post(
            reverse("admin:taggit_tag_merge_tags"), {"target_tag": second.pk}
        )
        self.assertEqual(response.status_code, 302)

        # every item moved to the chosen tag, and no tag was created
        for food in (self.apple, self.pear, self.peach):
            self.assertIn(second.pk, {tag.pk for tag in food.tags.all()})
        moved = TaggedItem.objects.filter(tag__in=[first, variant])
        self.assertFalse(moved.exists())
        self.assertEqual(TaggedItem.objects.filter(tag=second).count(), 3)
        self.assertEqual(Tag.objects.count(), tag_count)

    def test_tag_merging_target_must_be_selected(self):
        """Neither an unselected tag nor a typed name can be the target."""
        tags = {tag.name: tag for tag in Tag.objects.all()}
        tag_count = len(tags)
        self.select_for_merge([tags["red"], tags["RED"]])

        # a tag outside the selection, or a name, is not a target
        url = reverse("admin:taggit_tag_merge_tags")
        outside = {"target_tag": tags["Yellow"].pk}
        by_name = {"new_tag_name": "Green"}
        for data in (outside, by_name):
            response = self.client.post(url, data)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["form"].errors)
        self.assertEqual(Tag.objects.count(), tag_count)
        pear_tags = {tag.name for tag in self.pear.tags.all()}
        self.assertSetEqual(pear_tags, {"red", "RED"})
