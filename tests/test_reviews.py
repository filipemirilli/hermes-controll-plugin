import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("controll_test", Path(__file__).resolve().parents[1] / "tools.py")
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)


class ReviewsTests(unittest.TestCase):
    def setUp(self):
        self.session = {"HERMES_SESSION_PLATFORM": "telegram", "HERMES_SESSION_CHAT_ID": "101",
                        "HERMES_SESSION_USER_ID": "101", "HERMES_SESSION_MESSAGE_ID": "450"}
        context = types.ModuleType("gateway.session_context")
        context.get_session_env = self.session.get
        modules = patch.dict(sys.modules, {"gateway": types.ModuleType("gateway"), "gateway.session_context": context})
        modules.start()
        self.addCleanup(modules.stop)

    def test_private_sender_comes_from_gateway(self):
        with patch.object(tools, "_api_request", return_value={"items":[]}) as api:
            tools.reviews({"action":"list", "telegram_chat":"202"})
            api.assert_called_once_with("GET", "/api/integrations/reviews", telegram_chat="101")
            for platform, chat in [("telegram","-1"), ("telegram","202"), ("discord","101")]:
                self.session.update(HERMES_SESSION_PLATFORM=platform, HERMES_SESSION_CHAT_ID=chat)
                self.assertFalse(json.loads(tools.reviews({"action":"list"}))["ok"])
            self.assertEqual(api.call_count, 1)

    def test_question_keeps_message_identity(self):
        with patch.object(tools, "_api_request", return_value={"ok":True}) as api:
            args = {"action":"ask", "description":"Feira", "amount":15.5, "date":"2026-12-10", "line":2}
            for _ in range(2):
                self.assertTrue(json.loads(tools.reviews(args))["ok"])
                self.assertEqual(api.call_args.args[2]["messageId"], "450-2")

    def test_post_never_changes_value_or_accepts_string_flags(self):
        with patch.object(tools, "_api_request", return_value={"ok":True}) as api:
            result = tools.reviews({"action":"post", "id":3, "category":"Mercado", "source_person":"Conjunta",
                                    "amount":999, "remember":"true", "allow_duplicate":"false"})
            self.assertTrue(json.loads(result)["ok"])
            self.assertEqual(api.call_args.args[1], "/api/integrations/reviews/3")
            data = api.call_args.args[2]
            self.assertFalse(data["remember"])
            self.assertFalse(data["allowDuplicate"])
            self.assertNotIn("amount", data)

    def test_ignore_never_creates_a_transaction(self):
        with patch.object(tools, "_api_request", return_value={"ok":True}) as api:
            tools.reviews({"id":55, "action":"ignore"})
            api.assert_called_once_with("POST", "/api/integrations/reviews/55",
                                        {"action":"ignore"}, telegram_chat="101")

    def test_protect_all_telegram_tools(self):
        with patch.object(tools.request, "build_opener") as opener, patch.dict(
            tools.os.environ,
            CONTROLL_API_TOKEN="test",
            CONTROLL_API_URL="https://controll.example.com",
        ):
            opener.return_value.open.return_value.__enter__.return_value.read.return_value=b'{"items":[]}'
            tools.list_transactions({})
            self.assertEqual(opener.return_value.open.call_args.args[0].get_header("X-controll-telegram"), "101")
            self.session["HERMES_SESSION_CHAT_TYPE"]="group"
            self.assertFalse(json.loads(tools.list_transactions({}))["ok"])
            self.assertEqual(opener.return_value.open.call_count, 1)

    def test_ids_and_confirmation_are_strict(self):
        with patch.object(tools,"_api_request",return_value={"ok":True}) as api:
            for ref in (1.2,True,0,10**30):
                self.assertFalse(json.loads(tools.reviews({"id":ref,"action":"ignore"}))["ok"])
            api.assert_not_called()
            tools.create_transaction(dict(description="Loja",category="Mercado",type="expense",date="2026-12-20",
                                          amount=5,payment_method="debit",payment_bank="Banco",source_person="Conjunta",
                                          allow_duplicate="false"))
            self.assertIs(api.call_args.args[2]["allowDuplicate"], False)

    def test_post_normalizes_payment_and_validates_ask_type_and_chat_type(self):
        with patch.object(tools, "_api_request", return_value={"ok": True}) as api:
            ok = json.loads(tools.reviews({
                "action": "post", "id": 7, "category": "Mercado", "source_person": "conjunta",
                "payment_method": "Cartão de crédito", "payment_bank": "  Banco  Inter ",
                "due_date": "2026-12-25",
            }))
            self.assertTrue(ok["ok"])
            payload = api.call_args.args[2]
            self.assertEqual(payload["paymentMethod"], "credit")
            self.assertEqual(payload["paymentBank"], "Banco Inter")
            self.assertEqual(payload["sourcePerson"], "Conjunta")
            self.assertEqual(payload["dueDate"], "2026-12-25")

            bad_due = json.loads(tools.reviews({
                "action": "post", "id": 7, "category": "Mercado", "source_person": "Filipe",
                "due_date": "25/12/2026",
            }))
            self.assertFalse(bad_due["ok"])

            bad_type = json.loads(tools.reviews({
                "action": "ask", "description": "Feira", "amount": 10, "date": "2026-12-10", "type": "transfer",
            }))
            self.assertFalse(bad_type["ok"])

            self.session["HERMES_SESSION_CHAT_TYPE"] = "forum"
            blocked = json.loads(tools.reviews({"action": "list"}))
            self.assertFalse(blocked["ok"])
            self.assertEqual(api.call_count, 1)

    def test_dm_chat_type_accepted_and_non_private_or_spoofed_rejected(self):
        with patch.object(tools, "_api_request", return_value={"ok": True, "items": []}) as api:
            self.session["HERMES_SESSION_CHAT_TYPE"] = "dm"
            self.assertTrue(json.loads(tools.reviews({"action": "list"}))["ok"])
            self.assertTrue(json.loads(tools.reviews({
                "action": "ask", "description": "Feira", "amount": 12.5, "date": "2026-12-10",
            }))["ok"])
            self.assertTrue(json.loads(tools.reviews({
                "action": "post", "id": 9, "category": "Energia", "source_person": "Conjunta",
                "description": "Conta de luz Enel", "confirm_utility_bill": True,
            }))["ok"])
            self.assertIs(api.call_args.args[2]["confirmUtilityBill"], True)
            self.assertTrue(json.loads(tools.reviews({
                "action": "post", "id": 10, "category": "Energia", "source_person": "Conjunta",
                "description": "Conta de luz Enel", "confirm_utility_bill": "true",
            }))["ok"])
            self.assertIs(api.call_args.args[2]["confirmUtilityBill"], False)
            self.assertTrue(json.loads(tools.reviews({"action": "ignore", "id": 11}))["ok"])
            self.assertTrue(json.loads(tools.list_transactions({}))["ok"])
            calls_when_valid = api.call_count

            for bad_type in ("group", "supergroup", "channel", "forum"):
                self.session["HERMES_SESSION_CHAT_TYPE"] = bad_type
                self.assertFalse(json.loads(tools.reviews({"action": "list"}))["ok"])

            self.session["HERMES_SESSION_CHAT_TYPE"] = "dm"
            self.session["HERMES_SESSION_USER_ID"] = "202"
            self.assertFalse(json.loads(tools.reviews({"action": "list"}))["ok"])
            self.assertEqual(api.call_count, calls_when_valid)

    def test_transfer_confirmation_requires_explicit_boolean(self):
        self.session["HERMES_SESSION_CHAT_TYPE"] = "dm"
        with patch.object(tools, "_api_request", return_value={"ok":True}) as api:
            for value in ("true", False, True, 1):
                result = tools.reviews({"id":12, "action":"post", "source_person":"Filipe",
                                        "category":"Cromoz", "payment_method":"account",
                                        "confirm_transfer":value})
                self.assertTrue(json.loads(result)["ok"])
                payload = api.call_args.args[2]
                self.assertIs(payload["confirmTransfer"], value is True)
                self.assertEqual(payload["paymentMethod"], "account")

    def test_cron_telegram_session_and_mark_asked(self):
        self.session.clear()
        self.session.update(
            HERMES_SESSION_PLATFORM="",
            HERMES_CRON_SESSION="1",
            HERMES_CRON_AUTO_DELIVER_PLATFORM="telegram",
            HERMES_CRON_AUTO_DELIVER_CHAT_ID="900000001",
        )
        with patch.object(tools, "_api_request", return_value={"ok": True, "marked": 2}) as api:
            self.assertTrue(json.loads(tools.reviews({"action": "list"}))["ok"])
            self.assertEqual(api.call_args.kwargs["telegram_chat"], "900000001")
            self.assertTrue(json.loads(tools.reviews({"action": "mark_asked", "ids": [1, 2, 2]}))["ok"])
            api.assert_called_with("POST", "/api/integrations/reviews/ack", {"ids": [1, 2]}, telegram_chat="900000001")
            self.assertTrue(json.loads(tools.reviews({"action": "ignore", "id": 3}))["ok"])
            self.assertTrue(json.loads(tools.reviews({
                "action": "post", "id": 4, "category": "CGE (CLT)", "source_person": "Filipe",
            }))["ok"])

            for bad_ids in ([], ["1"], [True], [0], list(range(1, 202))):
                self.assertFalse(json.loads(tools.reviews({"action": "mark_asked", "ids": bad_ids}))["ok"])

        with patch.object(tools.request, "build_opener") as opener, patch.dict(
            tools.os.environ,
            CONTROLL_API_TOKEN="test",
            CONTROLL_API_URL="https://controll.example.com",
        ):
            opener.return_value.open.return_value.__enter__.return_value.read.return_value = b'{"items":[]}'
            tools.list_transactions({})
            self.assertEqual(opener.return_value.open.call_args.args[0].get_header("X-controll-telegram"), "900000001")

        self.session["HERMES_CRON_AUTO_DELIVER_CHAT_ID"] = "-100123456"
        self.assertFalse(json.loads(tools.reviews({"action": "list"}))["ok"])

        self.session["HERMES_CRON_AUTO_DELIVER_CHAT_ID"] = "900000001"
        self.session["HERMES_SESSION_PLATFORM"] = "discord"
        self.assertFalse(json.loads(tools.reviews({"action": "list"}))["ok"])
