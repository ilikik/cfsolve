import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cf" / "diag"))
import profile_field_variants as pfv  # noqa: E402

OLD_UA = "TestAgent/1.0 (Windows NT 10.0; Win64; x64) Chrome/158.0.0.0 Safari/537.36"
OLD_FULL = "158.0.8127.108"
REFERENCE = "ref-test"


def high_entropy(major="158", full=OLD_FULL):
    return {
        "brands": [
            {"brand": "Chromium", "version": major},
            {"brand": "Not.A/Brand", "version": "24"},
            {"brand": "Google Chrome", "version": major},
        ],
        "fullVersionList": [
            {"brand": "Chromium", "version": full},
            {"brand": "Not.A/Brand", "version": "24.0.0.0"},
            {"brand": "Google Chrome", "version": full},
        ],
        "mobile": False,
        "model": "",
        "platform": "Windows",
        "platformVersion": "19.0.0",
        "architecture": "x86",
        "bitness": "64",
    }


def make_answer(major="158", full=OLD_FULL):
    locale_fields = {
        field_name: copy.deepcopy(old)
        for (probe_id, field_name), (old, _new) in pfv.LOCALE_EN_US_FIELD_CHANGES.items()
        if probe_id == "14"
    }
    locale_fields["_e3d8cb3e985490e5adb13e5c"] = True
    keyboard_fields = {
        field_name: copy.deepcopy(old)
        for (probe_id, field_name), (old, _new) in pfv.LOCALE_EN_US_FIELD_CHANGES.items()
        if probe_id == "13"
    }
    keyboard_fields["_a3c206b76f31c18a28204a52"] = {"KeyA": "a"}
    return {
        "reference": REFERENCE,
        "probes": {
            "2": {"fields": {"_env": {"permission": "denied"}}},
            "12": {"fields": {"_he": high_entropy(major, full)}},
            "13": {"fields": keyboard_fields},
            "14": {"fields": locale_fields},
            "27": {"fields": {
                "_fonts": ["_" + "a" * 24, "_" + "b" * 24, "_" + "c" * 24],
                "_count": 3,
            }},
            "37": {"fields": {"_webgl": [
                ["WebKit", "WebKit WebGL"],
                ["Google Inc. (NVIDIA)", f"ANGLE (NVIDIA, {pfv.GPU_MODEL_OLD} Direct3D11 vs_5_0 ps_5_0, D3D11)"],
            ]}},
        },
        "navigator": {
            "userAgent": OLD_UA,
            "platform": "Win32",
            "languages": ["zh-CN", "zh"],
            "hardwareConcurrency": 24,
            "deviceMemory": 32,
        },
        "globals": {},
    }


def make_baseline_fixture(root: Path):
    profile = {
        "engine": "chromium",
        "transport": {
            "profile": "chrome_149",
            "platform": "linux",
            "headers": {
                "User-Agent": OLD_UA,
                "sec-ch-ua": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
                "sec-ch-ua-platform": '"Windows"',
                "sec-ch-ua-platform-version": '"19.0.0"',
                "sec-ch-ua-arch": '"x86"',
                "sec-ch-ua-bitness": '"64"',
                "sec-ch-ua-model": '""',
                "sec-ch-ua-mobile": "?0",
                "sec-ch-ua-full-version": f'"{OLD_FULL}"',
                "sec-ch-ua-full-version-list": (
                    f'"Chromium";v="{OLD_FULL}", "Not.A/Brand";v="24.0.0.0", '
                    f'"Google Chrome";v="{OLD_FULL}"'
                ),
            },
        },
        "second": {
            "facts": {
                "navigator": {"hardwareConcurrency": 12},
                "connection": {
                    "downlink": 1.5, "effectiveType": "4g", "rtt": 100, "saveData": False,
                },
            },
            "image": {"effective_type": "4g", "online": True},
        },
        "browser": {"inner_width": 1280, "inner_height": 720},
        "interaction": {
            "width": 300,
            "height": 65,
            "checkbox": {"x": 9, "y": 20.5, "width": 168.125, "height": 24},
            "ready_delay_ms": 1000,
            "device_pixel_ratio": 1,
            "touch": False,
        },
        "answers": "answers/answers.json",
        "challenge_page_answers": "answers/challenge-page-answers.json",
    }
    (root / "answers").mkdir(parents=True)
    (root / "chrome-149-linux.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
    (root / "answers" / "answers.json").write_text(json.dumps(make_answer(), indent=2), encoding="utf-8")
    (root / "answers" / "challenge-page-answers.json").write_text(
        json.dumps(make_answer(), indent=2), encoding="utf-8"
    )
    return root


class ProfileVariantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_baseline_fixture(Path(self.tmp.name))
        self.baseline = pfv.load_baseline(self.root, expected_reference=REFERENCE)

    def tearDown(self):
        self.tmp.cleanup()

    def test_high_entropy_discovery_is_structural(self):
        pid, field, obj = pfv.find_high_entropy_user_agent(self.baseline["answers"]["answers/answers.json"])
        self.assertEqual(pid, "12")
        self.assertEqual(field, "_he")
        self.assertIn("brands", obj)

    def test_mapping_report_finds_identity_paths(self):
        report = pfv.mapping_report(self.baseline)
        answer = report["answers"]["answers/answers.json"]
        self.assertEqual(answer["high_entropy_user_agent"]["path"], "probes.12.fields._he")
        self.assertEqual(answer["navigator_path"], "navigator")
        self.assertEqual(report["profile"]["http_identity_paths"]["user_agent"], "transport.headers.User-Agent")
        self.assertTrue(any(item["id"] == "http_ua_149" for item in report["variant_plan"]))
        self.assertIn("host_timezone", report)
        self.assertIn("graphics_renderer", answer["replayed_device_answers"])

    def test_http_identity_updates_every_representation(self):
        profile, answers, changes = pfv.build_variant(
            self.baseline,
            {"kind": "http_identity", "target": {"major": 149}},
        )
        self.assertEqual(profile["transport"]["headers"]["User-Agent"].split("Chrome/")[1].split()[0], "149.0.0.0")
        self.assertIn('v="149"', profile["transport"]["headers"]["sec-ch-ua"])
        self.assertIn("149.0.0.0", profile["transport"]["headers"]["sec-ch-ua-full-version"])
        self.assertIn("149.0.0.0", profile["transport"]["headers"]["sec-ch-ua-full-version-list"])
        for answer in answers.values():
            self.assertEqual(answer["reference"], REFERENCE)
            self.assertIn("Chrome/149.0.0.0", answer["navigator"]["userAgent"])
            pid, field, high_entropy = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(high_entropy["brands"][0]["version"], "149")
            self.assertEqual(high_entropy["fullVersionList"][2]["version"], "149.0.0.0")
        self.assertTrue(any(change["path"].endswith("navigator.userAgent") for change in changes))
        self.assertTrue(any("brands[0].version" in change["path"] for change in changes))

    def test_generation_does_not_touch_canonical_files(self):
        paths = [
            self.root / "chrome-149-linux.json",
            self.root / "answers" / "answers.json",
            self.root / "answers" / "challenge-page-answers.json",
        ]
        before = [pfv.sha256_file(path) for path in paths]
        profile, answers, _ = pfv.build_variant(
            self.baseline, {"kind": "http_identity", "target": {"major": 149}}
        )
        pfv.write_profile_dir(self.root / "variant-out", profile, answers)
        after = [pfv.sha256_file(path) for path in paths]
        self.assertEqual(before, after)
        self.assertTrue((self.root / "variant-out" / "chrome-149-linux.json").exists())
        self.assertTrue((self.root / "variant-out" / "answers" / "answers.json").exists())

    def test_reference_mismatch_is_rejected(self):
        answer_path = self.root / "answers" / "challenge-page-answers.json"
        answer = json.loads(answer_path.read_text(encoding="utf-8"))
        answer["reference"] = "different"
        answer_path.write_text(json.dumps(answer), encoding="utf-8")
        with self.assertRaises(pfv.VariantError):
            pfv.load_baseline(self.root, expected_reference=REFERENCE)

    def test_missing_high_entropy_structure_fails_closed(self):
        answer_path = self.root / "answers" / "answers.json"
        answer = json.loads(answer_path.read_text(encoding="utf-8"))
        del answer["probes"]["12"]
        answer_path.write_text(json.dumps(answer), encoding="utf-8")
        baseline = pfv.load_baseline(self.root, expected_reference=REFERENCE)
        with self.assertRaises(pfv.VariantError):
            pfv.build_variant(baseline, {"kind": "http_identity", "target": {"major": 149}})

    def test_unsynchronized_high_entropy_major_fails_closed(self):
        answer_path = self.root / "answers" / "answers.json"
        answer = json.loads(answer_path.read_text(encoding="utf-8"))
        answer["probes"]["12"]["fields"]["_he"]["brands"][0]["version"] = "157"
        answer_path.write_text(json.dumps(answer), encoding="utf-8")
        baseline = pfv.load_baseline(self.root, expected_reference=REFERENCE)
        with self.assertRaises(pfv.VariantError):
            pfv.build_variant(baseline, {"kind": "http_identity", "target": {"major": 149}})

    def test_navigator_variant_syncs_profile_and_answers(self):
        profile, answers, changes = pfv.build_variant(
            self.baseline,
            {"kind": "navigator", "target": {"field": "deviceMemory", "value": 8}},
        )
        self.assertEqual(profile["second"]["facts"]["navigator"]["deviceMemory"], 8)
        for answer in answers.values():
            self.assertEqual(answer["navigator"]["deviceMemory"], 8)
        self.assertTrue(any("second.facts.navigator.deviceMemory" in change["path"] for change in changes))

    def test_unknown_navigator_field_is_rejected(self):
        with self.assertRaises(pfv.VariantError):
            pfv.build_variant(
                self.baseline,
                {"kind": "navigator", "target": {"field": "screen", "value": 1}},
            )

    def test_locale_variant_syncs_intl_keyboard_and_languages(self):
        profile, answers, changes = pfv.build_variant(
            self.baseline,
            {"kind": "locale_intl", "target": {"locale": "en-US"}},
        )
        self.assertEqual(profile["second"]["facts"]["navigator"]["languages"], ["en-US", "en"])
        for answer in answers.values():
            self.assertEqual(answer["navigator"]["languages"], ["en-US", "en"])
            self.assertEqual(answer["probes"]["14"]["fields"]["_7cf0df6a7fc8281cec37f775"], "en-US")
            self.assertEqual(
                answer["probes"]["14"]["fields"]["_17a81c0d36c074cd4b386d7e"],
                "December at China Standard Time",
            )
            self.assertEqual(answer["probes"]["13"]["fields"]["_121fd68492b7fe72a897be54"], "en-us")
        self.assertTrue(any("navigator.languages" in change["path"] for change in changes))

    def test_locale_variant_rejects_wrong_baseline_locale(self):
        answer_path = self.root / "answers" / "answers.json"
        answer = json.loads(answer_path.read_text(encoding="utf-8"))
        answer["navigator"]["languages"] = ["en-US", "en"]
        answer_path.write_text(json.dumps(answer), encoding="utf-8")
        baseline = pfv.load_baseline(self.root, expected_reference=REFERENCE)
        with self.assertRaises(pfv.VariantError):
            pfv.build_variant(baseline, {"kind": "locale_intl", "target": {"locale": "en-US"}})

    def test_locale_variant_rejects_missing_intl_structure(self):
        answer_path = self.root / "answers" / "answers.json"
        answer = json.loads(answer_path.read_text(encoding="utf-8"))
        del answer["probes"]["14"]["fields"]["_fdc74a44419b9cc4c3a5b4e9"]
        answer_path.write_text(json.dumps(answer), encoding="utf-8")
        baseline = pfv.load_baseline(self.root, expected_reference=REFERENCE)
        with self.assertRaises(pfv.VariantError):
            pfv.build_variant(baseline, {"kind": "locale_intl", "target": {"locale": "en-US"}})

    def test_graphics_variant_replaces_renderer_model(self):
        profile, answers, changes = pfv.build_variant(
            self.baseline, {"kind": "graphics", "target": {"gpu_model": pfv.GPU_MODEL_NEW}}
        )
        for answer in answers.values():
            renderer = answer["probes"]["37"]["fields"]["_webgl"][1][1]
            self.assertIn(pfv.GPU_MODEL_NEW, renderer)
            self.assertNotIn(pfv.GPU_MODEL_OLD, renderer)
        self.assertTrue(any("_webgl[1][1]" in change["path"] for change in changes))

    def test_fonts_variant_removes_one_font_and_updates_count(self):
        profile, answers, changes = pfv.build_variant(
            self.baseline, {"kind": "fonts", "target": {"remove_font_count": 1}}
        )
        for answer in answers.values():
            fields = answer["probes"]["27"]["fields"]
            self.assertEqual(len(fields["_fonts"]), 2)
            self.assertEqual(fields["_count"], 2)
        self.assertTrue(any(change["path"].endswith("._count") for change in changes))

    def test_environment_permission_variant_changes_unique_string(self):
        profile, answers, changes = pfv.build_variant(
            self.baseline, {"kind": "environment", "target": {"permission": "default"}}
        )
        for answer in answers.values():
            self.assertEqual(answer["probes"]["2"]["fields"]["_env"]["permission"], "default")
        self.assertTrue(any("probes.2.fields._env.permission" in change["path"] for change in changes))

    def test_replay_variant_fails_closed_when_structure_is_missing(self):
        answer_path = self.root / "answers" / "answers.json"
        answer = json.loads(answer_path.read_text(encoding="utf-8"))
        del answer["probes"]["37"]
        answer_path.write_text(json.dumps(answer), encoding="utf-8")
        baseline = pfv.load_baseline(self.root, expected_reference=REFERENCE)
        with self.assertRaises(pfv.VariantError):
            pfv.build_variant(baseline, {"kind": "graphics", "target": {"gpu_model": pfv.GPU_MODEL_NEW}})

    def test_combination_applies_all_selected_operations(self):
        descriptor = pfv.variant_plan("combination")[0]
        profile, answers, changes = pfv.build_variant(self.baseline, descriptor)
        self.assertEqual(profile["second"]["facts"]["navigator"]["deviceMemory"], 8)
        for answer in answers.values():
            self.assertIn(pfv.GPU_MODEL_NEW, answer["probes"]["37"]["fields"]["_webgl"][1][1])
            self.assertEqual(len(answer["probes"]["27"]["fields"]["_fonts"]), 2)
        self.assertEqual(answer["probes"]["2"]["fields"]["_env"]["permission"], "default")
        self.assertGreaterEqual(len(changes), 6)

    def test_worker_navigator_expansion_plan(self):
        descriptors = pfv.variant_plan("worker_navigator_expansion")
        by_id = {item["id"]: item["target"] for item in descriptors}
        self.assertEqual(by_id["nav_hardwareconcurrency_8_retest"]["value"], 8)
        self.assertEqual(by_id["nav_hardwareconcurrency_12"]["value"], 12)
        self.assertEqual(by_id["nav_devicememory_4"]["value"], 4)
        self.assertEqual(by_id["nav_devicememory_16"]["value"], 16)

    def test_client_hint_variant_syncs_headers_and_answers(self):
        profile, answers, changes = pfv.build_variant(
            self.baseline,
            {"kind": "client_hint", "target": {"field": "platformVersion", "value": "15.0.0"}},
        )
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-platform-version"], '"15.0.0"')
        for answer in answers.values():
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(he["platformVersion"], "15.0.0")
        self.assertTrue(any("sec-ch-ua-platform-version" in change["path"] for change in changes))
        self.assertTrue(any("platformVersion" in change["path"] for change in changes))

    def test_http_high_entropy_plan(self):
        descriptors = pfv.variant_plan("http_high_entropy_expansion")
        by_id = {item["id"]: item["target"] for item in descriptors}
        self.assertEqual(by_id["http_platform_version_15"]["value"], "15.0.0")
        self.assertEqual(by_id["http_architecture_arm"]["value"], "arm")
        self.assertEqual(by_id["http_bitness_32"]["value"], "32")

    def test_build_version_variant_only_changes_build_fields(self):
        descriptor = pfv.variant_plan("http_build_version_expansion")[0]
        profile, answers, changes = pfv.build_variant(self.baseline, descriptor)
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-full-version"], '"158.0.8127.109"')
        self.assertIn("158.0.8127.109", profile["transport"]["headers"]["sec-ch-ua-full-version-list"])
        for answer in answers.values():
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(he["fullVersionList"][0]["version"], "158.0.8127.109")
            self.assertEqual(he["brands"][0]["version"], "158")
        self.assertTrue(any("sec-ch-ua-full-version" in change["path"] for change in changes))
        self.assertTrue(any("fullVersionList[0]" in change["path"] for change in changes))

    def test_brand_grease_variant_syncs_headers_and_answers(self):
        descriptor = pfv.variant_plan("http_brand_grease_expansion")[0]
        profile, answers, changes = pfv.build_variant(self.baseline, descriptor)
        self.assertIn("Not)A;Brand", profile["transport"]["headers"]["sec-ch-ua"])
        self.assertIn("Not)A;Brand", profile["transport"]["headers"]["sec-ch-ua-full-version-list"])
        for answer in answers.values():
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(
                [item["brand"] for item in he["brands"]],
                ["Google Chrome", "Chromium", "Not)A;Brand"],
            )
            self.assertEqual(he["brands"][0]["version"], "158")
        self.assertTrue(any("sec-ch-ua" in change["path"] for change in changes))

    def test_platform_variant_changes_os_fields(self):
        descriptors = {item["id"]: item for item in pfv.variant_plan("http_platform_expansion")}
        profile, answers, changes = pfv.build_variant(self.baseline, descriptors["http_platform_linux"])
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-platform"], '"Linux"')
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-platform-version"], '""')
        self.assertIn("X11; Linux x86_64", profile["transport"]["headers"]["User-Agent"])
        self.assertEqual(profile["second"]["facts"]["navigator"]["platform"], "Linux x86_64")
        for answer in answers.values():
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(he["platform"], "Linux")
            self.assertEqual(he["platformVersion"], "")
            self.assertEqual(answer["navigator"]["platform"], "Linux x86_64")
            self.assertIn("X11; Linux x86_64", answer["navigator"]["userAgent"])
        self.assertTrue(any("sec-ch-ua-platform" in change["path"] for change in changes))
        profile2, answers2, _changes = pfv.build_variant(
            self.baseline, descriptors["http_platform_linux_no_ua"]
        )
        self.assertIn("Windows NT", profile2["transport"]["headers"]["User-Agent"])
        for answer in answers2.values():
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(he["platform"], "Linux")

    def test_transport_variants_change_network_profile_fields(self):
        descriptors = {item["id"]: item for item in pfv.variant_plan("transport_expansion")}
        profile, _answers, changes = pfv.build_variant(
            self.baseline, descriptors["transport_platform_windows"]
        )
        self.assertEqual(profile["transport"]["platform"], "windows")
        self.assertTrue(any(change["path"] == "transport.platform" for change in changes))
        profile, _answers, changes = pfv.build_variant(
            self.baseline, descriptors["transport_profile_chrome_146"]
        )
        self.assertEqual(profile["transport"]["profile"], "chrome_146")
        self.assertTrue(any(change["path"] == "transport.profile" for change in changes))

    def test_mega_combination_builds(self):
        descriptors = {item["id"]: item for item in pfv.variant_plan("mega_combination")}
        profile, answers, _changes = pfv.build_variant(self.baseline, descriptors["mega_windows_combo"])
        self.assertEqual(profile["second"]["facts"]["navigator"]["hardwareConcurrency"], 12)
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-full-version"], '"158.0.8127.109"')
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-arch"], '"arm"')
        self.assertEqual(profile["browser"]["inner_width"], 1366)
        self.assertEqual(profile["interaction"]["device_pixel_ratio"], 2.0)
        self.assertIs(profile["interaction"]["touch"], True)
        for answer in answers.values():
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(he["platformVersion"], "15.0.0")
            self.assertEqual(he["architecture"], "arm")
        profile, answers, _changes = pfv.build_variant(self.baseline, descriptors["mega_linux_combo"])
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-platform"], '"Linux"')
        self.assertIn("Windows NT", profile["transport"]["headers"]["User-Agent"])
        self.assertEqual(profile["second"]["facts"]["navigator"]["platform"], "Linux x86_64")
        for answer in answers.values():
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(he["platform"], "Linux")
            self.assertEqual(he["architecture"], "arm")

    def test_experimental_random_stability_plan(self):
        descriptors = pfv.variant_plan("experimental_random_stability")
        self.assertEqual(len(descriptors), 6)
        self.assertEqual(descriptors[0]["id"], "stability_all_experimental")
        self.assertEqual(
            {item["id"] for item in descriptors},
            {
                "stability_all_experimental",
                "stability_random_01", "stability_random_02", "stability_random_03",
                "stability_random_04", "stability_random_05",
            },
        )
        all_ops = descriptors[0]["target"]["operations"]
        self.assertTrue(any(op["kind"] == "graphics" for op in all_ops))
        self.assertTrue(any(op["kind"] == "platform" for op in all_ops))
        all_ops_by_id = {
            item["id"]: item["target"]["operations"] for item in descriptors[1:]
        }
        self.assertTrue(any(
            op["kind"] == "worker_navigator_extra"
            for ops in all_ops_by_id.values() for op in ops
        ))
        for descriptor in descriptors:
            pfv.build_variant(self.baseline, descriptor)

    def test_connection_variant_syncs_network_facts(self):
        descriptor = pfv.variant_plan("connection_facts_expansion")[0]
        profile, answers, changes = pfv.build_variant(self.baseline, descriptor)
        self.assertEqual(profile["second"]["facts"]["connection"]["effectiveType"], "3g")
        self.assertEqual(profile["second"]["facts"]["connection"]["downlink"], 0.6)
        self.assertEqual(profile["second"]["facts"]["connection"]["rtt"], 350)
        self.assertEqual(profile["second"]["image"]["effective_type"], "3g")
        self.assertTrue(any("second.facts.connection.effectiveType" in change["path"] for change in changes))
        self.assertTrue(any("second.image.effective_type" in change["path"] for change in changes))

    def test_worker_navigator_combination_plan_and_build(self):
        descriptors = pfv.variant_plan("worker_navigator_combination")
        self.assertEqual({item["id"] for item in descriptors}, {
            "worker_combo_dm8_hc8", "worker_combo_dm4_hc12", "worker_combo_dm16_hc16",
        })
        profile, answers, _changes = pfv.build_variant(self.baseline, descriptors[0])
        self.assertEqual(profile["second"]["facts"]["navigator"]["deviceMemory"], 8)
        self.assertEqual(profile["second"]["facts"]["navigator"]["hardwareConcurrency"], 8)
        for answer in answers.values():
            self.assertEqual(answer["navigator"]["deviceMemory"], 8)
            self.assertEqual(answer["navigator"]["hardwareConcurrency"], 8)

    def test_safe_fields_combination_plan_and_build(self):
        descriptors = pfv.variant_plan("safe_fields_combination")
        self.assertEqual({item["id"] for item in descriptors}, {
            "safe_combo_x86_32", "safe_combo_arm_64",
        })
        by_id = {item["id"]: item for item in descriptors}
        profile, answers, _changes = pfv.build_variant(self.baseline, by_id["safe_combo_x86_32"])
        self.assertEqual(profile["second"]["facts"]["navigator"]["deviceMemory"], 4)
        self.assertEqual(profile["second"]["facts"]["navigator"]["hardwareConcurrency"], 12)
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-platform-version"], '"15.0.0"')
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-arch"], '"x86"')
        self.assertEqual(profile["transport"]["headers"]["sec-ch-ua-bitness"], '"32"')
        for answer in answers.values():
            self.assertEqual(answer["navigator"]["deviceMemory"], 4)
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(he["platformVersion"], "15.0.0")
            self.assertEqual(he["architecture"], "x86")
            self.assertEqual(he["bitness"], "32")
        profile2, answers2, _changes = pfv.build_variant(self.baseline, by_id["safe_combo_arm_64"])
        self.assertEqual(profile2["transport"]["headers"]["sec-ch-ua-arch"], '"arm"')
        self.assertEqual(profile2["transport"]["headers"]["sec-ch-ua-bitness"], '"64"')
        for answer in answers2.values():
            _, _, he = pfv.find_high_entropy_user_agent(answer)
            self.assertEqual(he["architecture"], "arm")
            self.assertEqual(he["bitness"], "64")
            self.assertEqual(he["platformVersion"], "10.0.0")

    def test_viewport_variant(self):
        descriptor = pfv.variant_plan("viewport_layout_expansion")[0]
        profile, _answers, changes = pfv.build_variant(self.baseline, descriptor)
        self.assertEqual(profile["browser"]["inner_width"], 1366)
        self.assertEqual(profile["browser"]["inner_height"], 768)
        self.assertTrue(any("browser.inner_width" in change["path"] for change in changes))

    def test_interaction_variants(self):
        descriptors = {item["id"]: item for item in pfv.variant_plan("interaction_display_expansion")}
        profile, _answers, _changes = pfv.build_variant(self.baseline, descriptors["interaction_dpr_2"])
        self.assertEqual(profile["interaction"]["device_pixel_ratio"], 2.0)
        profile, _answers, _changes = pfv.build_variant(self.baseline, descriptors["interaction_touch_true"])
        self.assertIs(profile["interaction"]["touch"], True)

    def test_worker_extra_variant_changes_only_facts(self):
        descriptors = {item["id"]: item for item in pfv.variant_plan("worker_navigator_extra_expansion")}
        profile, answers, changes = pfv.build_variant(self.baseline, descriptors["worker_platform_linux"])
        self.assertEqual(profile["second"]["facts"]["navigator"]["platform"], "Linux x86_64")
        for answer in answers.values():
            self.assertEqual(answer["navigator"]["platform"], "Win32")
        self.assertTrue(any("second.facts.navigator.platform" in change["path"] for change in changes))
        self.assertTrue(descriptors["worker_platform_linux"]["diagnostic"])


if __name__ == "__main__":
    unittest.main()
