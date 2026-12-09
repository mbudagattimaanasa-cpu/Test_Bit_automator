import json
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

from jsonl_reader import JsonlStateReader, is_finite_coordinate, parse_state_line


class CoordinateValidationTests(unittest.TestCase):
    def test_rejects_booleans(self) -> None:
        self.assertFalse(is_finite_coordinate(True))
        self.assertFalse(is_finite_coordinate(False))

    def test_rejects_non_numeric(self) -> None:
        self.assertFalse(is_finite_coordinate("1.0"))
        self.assertFalse(is_finite_coordinate(None))
        self.assertFalse(is_finite_coordinate([1]))

    def test_rejects_nan_and_inf(self) -> None:
        self.assertFalse(is_finite_coordinate(math.nan))
        self.assertFalse(is_finite_coordinate(math.inf))
        self.assertFalse(is_finite_coordinate(-math.inf))

    def test_accepts_int_and_float(self) -> None:
        self.assertTrue(is_finite_coordinate(0))
        self.assertTrue(is_finite_coordinate(-3.25))


class ParseStateLineTests(unittest.TestCase):
    def test_valid_object(self) -> None:
        state = parse_state_line('{"playerX": 1.5, "playerY": -2, "hasKey": false}')
        assert state is not None
        self.assertEqual(state["playerX"], 1.5)
        self.assertEqual(state["playerY"], -2.0)

    def test_rejects_array(self) -> None:
        self.assertIsNone(parse_state_line("[1, 2]"))

    def test_rejects_malformed(self) -> None:
        self.assertIsNone(parse_state_line('{"playerX": 1.0, "playerY":'))

    def test_boolean_coordinates(self) -> None:
        self.assertIsNone(parse_state_line('{"playerX": true, "playerY": 1.0}'))


class TailReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "game_state_log.jsonl")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_missing_file(self) -> None:
        reader = JsonlStateReader(os.path.join(self.tmp.name, "missing.jsonl"))
        self.assertIsNone(reader.read_last_state())

    def test_empty_and_blank_lines(self) -> None:
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("\n\n  \n")
        self.assertIsNone(JsonlStateReader(self.path).read_last_state())

    def test_skips_incomplete_then_returns_previous(self) -> None:
        good = json.dumps({"playerX": 3.0, "playerY": 4.0, "seq": 7})
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(good + "\n")
            handle.write('{"playerX": 9.0, "playerY":')
        state = JsonlStateReader(self.path).read_last_state()
        assert state is not None
        self.assertEqual(state["seq"], 7)

    def test_last_valid_wins(self) -> None:
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"playerX": 0, "playerY": 0, "seq": 1}) + "\n")
            handle.write("not-json\n")
            handle.write(json.dumps({"playerX": 8, "playerY": 1, "seq": 2}) + "\n")
        state = JsonlStateReader(self.path).read_last_state()
        assert state is not None
        self.assertEqual(state["seq"], 2)


if __name__ == "__main__":
    unittest.main()
