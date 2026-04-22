import unittest

from experiments.ours_lite.utils.json_parser import extract_first_json_object


class JsonParserTest(unittest.TestCase):
    def test_extract_plain_json(self) -> None:
        payload = extract_first_json_object('{"items": ["boat"]}')
        self.assertEqual(payload["items"], ["boat"])

    def test_extract_wrapped_json(self) -> None:
        payload = extract_first_json_object("Result:\n{\"entities\": [\"pig\"]}\nThanks")
        self.assertEqual(payload["entities"], ["pig"])


if __name__ == "__main__":
    unittest.main()
