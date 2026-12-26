"""Offline regression examples from one Focus. No adapter or network access."""
import unittest


def decode(frame):
    rx, *fields = frame.split()
    payload = bytes.fromhex(" ".join(fields))
    if len(payload) < 5 or payload[0] != len(payload) - 1 or payload[1] != 0x62:
        raise ValueError("Expected a complete unpadded positive single frame")
    size, multiplier, divisor = {
        ("7E8", "16c1"): (2, 100, 32768),
        ("728", "6185"): (1, 100, 255),  # comparison only
        ("728", "6180"): (3, 1, 10),
    }[rx.upper(), payload[2:4].hex()]
    if len(payload[4:]) != size:
        raise ValueError("Unexpected data length")
    return int.from_bytes(payload[4:], "big") * multiplier / divisor


class FocusTests(unittest.TestCase):
    def test_pcm(self):
        self.assertAlmostEqual(decode("7E8 05 62 16 C1 31 C7"), 38.88855, places=5)

    def test_cluster_candidate(self):
        self.assertAlmostEqual(decode("728 04 62 61 85 1D"), 11.37255, places=5)

    def test_odometer(self):
        self.assertEqual(decode("728 06 62 61 80 16 F8 04"), 150528.4)

    def test_wrong_module(self):
        with self.assertRaises(KeyError):
            decode("728 05 62 16 C1 31 C7")

    def test_invalid_frames(self):
        for frame in ("7E8 03 7F 22 31", "7E8 05 62 16 C1 31", "7E8 04 62 16 C1 31"):
            with self.assertRaises(ValueError):
                decode(frame)


if __name__ == "__main__":
    unittest.main()
