"""Détection des capacités, préférences et garde-fous du lecteur sélectionné."""
import json
import unittest
from unittest.mock import Mock, patch, call

import profiles
import relay
from profiles import Choice, Detection, restore

IP = "192.168.10.40"
INFO = "<device><model>N-50AE</model><selector id='2B' name='Network'/></device>"


def renderer(brand="Pioneer", model="N-50AE", mime="audio/wav"):
    unit = Mock(ip=IP, manufacturer=brand, model=model, identity="unit",
                services={"ConnectionManager", "AVTransport", "RenderingControl"})
    unit.state.return_value = "PLAYING"
    replies = {"GetProtocolInfo": {"Sink": "http-get:*:" + mime + ":*"},
               "GetMediaInfo": {"CurrentURI": "occupied", "NrTracks": "1"}}
    unit.call.side_effect = replies.__getitem__
    return unit


class Profiles(unittest.TestCase):
    @patch("profiles.time.sleep")
    @patch("profiles.probe")
    def test_retry_saved_player_only(self, probe, sleep):
        ready = Detection("pioneer", "known")
        probe.side_effect = [Detection(), ready, Detection(), Detection("upnp", "other")]
        previous = {"mode": "pioneer", "identity": "known"}
        self.assertEqual(profiles.detect_for_start(IP, previous), ready)
        self.assertEqual(profiles.detect_for_start(IP, {}), Detection())
        self.assertEqual(profiles.detect_for_start(IP, previous).identity, "other")
        sleep.assert_called_once_with(1)

    @patch("profiles.time.sleep")
    @patch("profiles.probe", return_value=Detection())
    def test_start_retries_end_in_safe_mode(self, probe, sleep):
        self.assertEqual(profiles.detect_for_start(IP, {"mode": "upnp"}).family, "catalogue")
        self.assertEqual(probe.call_count, 3)

    @patch("profiles.Renderer")
    @patch("pioneer.remote", return_value=INFO)
    def test_pioneer_in_use_is_identified_without_playback(self, remote, factory):
        unit = factory.return_value = renderer()
        result = profiles.probe(IP)
        self.assertEqual(result.family, "pioneer")
        self.assertEqual(result.allowed, ["auto", "catalogue", "upnp", "pioneer", "continu"])
        self.assertEqual(restore(result, {}).mode(result), "pioneer")
        self.assertEqual(unit.call.call_args_list, [call("GetProtocolInfo"), call("GetMediaInfo")])
        unit.state.assert_called_once_with()
        remote.assert_called_once_with(IP, "NRIQSTN")
        self.assertEqual(Choice(autoplay=False).mode(result), "catalogue")
        self.assertEqual(Choice(autoplay=True, covers=False).mode(result), "continu")

    @patch("profiles.Renderer")
    @patch("pioneer.remote", side_effect=AssertionError("Commande propriétaire interdite"))
    def test_generic_must_opt_in(self, remote, factory):
        for unit in (renderer("Autre"), renderer(model="Autre"), renderer(mime="audio/x-wav")):
            factory.return_value = unit
            result = profiles.probe(IP)
            self.assertEqual(result.family, "upnp")
            self.assertEqual(result.allowed, ["auto", "catalogue", "upnp"])
            self.assertEqual(restore(result, {}).mode(result), "catalogue")
            self.assertEqual(Choice(autoplay=True).mode(result), "upnp")
            with self.assertRaises(ValueError):
                Choice("continu").mode(result)

    @patch("profiles.Renderer")
    @patch("pioneer.remote")
    def test_unconfirmed_pioneer_does_not_get_special_options(self, remote, factory):
        unit = factory.return_value = renderer()
        for value in (INFO.replace("N-50AE", "other"), INFO.replace("Network", "CD"), "<bad"):
            remote.return_value = value
            self.assertEqual(profiles.probe(IP).family, "upnp")
        remote.side_effect = OSError()
        self.assertEqual(profiles.probe(IP).family, "upnp")
        unit.services.remove("RenderingControl")
        self.assertEqual(profiles.probe(IP).family, "upnp")

    @patch("profiles.Renderer")
    def test_catalogue_fallback(self, factory):
        for mime in ("audio/flac", "*", "audio/*"):
            factory.return_value = renderer(mime=mime)
            self.assertEqual(profiles.probe(IP).allowed, ["auto", "catalogue"])
        unit = factory.return_value = renderer()
        unit.state.side_effect = TimeoutError()
        self.assertEqual(profiles.probe(IP).family, "catalogue")
        factory.side_effect = OSError()
        offline = profiles.probe(IP)
        self.assertEqual(Choice(autoplay=True).mode(offline), "catalogue")
        with self.assertRaises(ValueError):
            Choice("upnp").mode(offline)

    def test_migration_and_advanced_roundtrip(self):
        for family in ("upnp", "pioneer"):
            detected = Detection(family, "unit")
            for mode in detected.allowed:
                with self.subTest(family=family, mode=mode):
                    choice = Choice(mode, True, False)
                    data = json.loads(json.dumps(choice.settings(detected)))
                    self.assertEqual(restore(detected, data), choice)
        for family, old in (("upnp", "upnp"), ("pioneer", "pioneer"), ("pioneer", "continu"),
                            ("pioneer", "catalogue"), ("upnp", "catalogue")):
            device = Detection(family)
            choice = restore(device, {"mode": old})
            self.assertEqual(choice.profile, "auto")
            self.assertEqual(choice.mode(device), old)

    def test_never_transfer_an_override_to_another_player(self):
        current = Detection("pioneer", "current")
        saved = Choice("pioneer", True).settings(current)
        for other in (Detection("upnp", "current"), Detection("upnp", "another"),
                      Detection("pioneer", "another"), Detection()):
            self.assertEqual(restore(other, saved), Choice())

    @patch("relay.Renderer")
    def test_replaced_device_not_controlled(self, factory):
        unit = factory.return_value = renderer("Autre")
        audio = Mock()
        with self.assertRaisesRegex(ValueError, "changed"):
            relay.session(audio, IP, relay.Live(), Mock(sent=0), "ecoute", "upnp", 0,
                          False, Mock(), "other")
        unit.call.assert_not_called()
        audio.now.assert_not_called()
