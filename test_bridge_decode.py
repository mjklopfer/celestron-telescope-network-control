"""Decode only known device-scoped AUX meanings; no telescope IO."""
import unittest
from bridge_decode import describe_aux


def frame(src, dst, command, data=b''):
    body = bytes((len(data) + 3, src, dst, command)) + data
    return b'\x3b' + body + bytes((-sum(body) & 255,))


class DecodeTests(unittest.TestCase):
    def test_hand_controller_as_version_responder_and_as_motor_client(self):
        for controller in (0x04, 0x0d):
            self.assertIn('version request/echo', describe_aux(frame(0x20, controller, 0xfe)))
            self.assertIn('version reply: 5.34.2065', describe_aux(
                frame(controller, 0x20, 0xfe, bytes.fromhex('05 22 08 11'))))
            self.assertIn('Move negative request/echo: speed level 9', describe_aux(
                frame(controller, 0x10, 0x25, bytes([9]))))

    def test_targets_are_not_tracking_rates_or_encoder_resets(self):
        self.assertIn('GoTo fast', describe_aux(frame(32, 16, 2, b'\x40\x00\x00')))
        self.assertIn('90.000000° raw motor angle', describe_aux(frame(32, 16, 2, b'\x40\x00\x00')))
        self.assertIn('guide/tracking rate', describe_aux(frame(32, 17, 6, b'\x00\x05\x23')))
        self.assertNotIn('GoTo', describe_aux(frame(32, 17, 6, b'\x00\x05\x23')))
        self.assertIn('encoder reference', describe_aux(frame(32, 16, 4, b'\x00\x00\x00')))

    def test_device_scoping_and_unknowns(self):
        self.assertIn('Read year', describe_aux(frame(32, 0xb0, 4)))
        self.assertNotIn('encoder', describe_aux(frame(32, 0xb0, 4)))
        self.assertIn('Unknown', describe_aux(frame(32, 16, 0x83, b'\x01\x01')))
        self.assertIn('Unknown', describe_aux(frame(32, 0xb0, 0x83, b'\x01\x01')))
        self.assertIn('Set RTC month/day', describe_aux(frame(32, 0xb2, 0x83, b'\x01\x01')))
        self.assertIn('Set GoTo approach request/echo: negative approach', describe_aux(frame(32, 17, 0xfd, b'\x01')))
        self.assertIn('meaning unverified', describe_aux(frame(16, 32, 0x21, b'\x0c\xb2')))

    def test_cpwi_custom_rate_9(self):
        self.assertIn('configured 2.271°/s, maximum 3.250°/s',
                      describe_aux(frame(16, 32, 0x21, bytes.fromhex('08 df 0c b2'))))
        self.assertIn('2.800°/s', describe_aux(frame(32, 17, 0x20, bytes.fromhex('0a f0'))))
        self.assertIn('request/echo: disabled', describe_aux(frame(32, 16, 0x22, b'\x00')))
        self.assertIn('reply: enabled', describe_aux(frame(16, 32, 0x23, b'\x01')))
        self.assertIn('reply: write acknowledgment 01', describe_aux(frame(17, 32, 0x22, b'\x01')))
        self.assertIn('Unknown command 0x21', describe_aux(frame(0xb0, 32, 0x21)))

    def test_reply_echo_and_invalid_data(self):
        self.assertIn('5.24', describe_aux(frame(16, 32, 0xfe, b'\x05\x18')))
        self.assertIn('request/echo', describe_aux(frame(32, 16, 0x24, b'\x00')))
        self.assertIn('STOP', describe_aux(frame(32, 16, 0x24, b'\x00')))
        self.assertIn('reply', describe_aux(frame(16, 32, 0x24, b'\x01')))
        self.assertIn('Unexpected payload', describe_aux(frame(16, 32, 0xfc, b'\xff')))
        self.assertIn('UTC time reply: 12:30:45', describe_aux(frame(0xb0, 32, 0x33, bytes((12, 30, 45)))))
