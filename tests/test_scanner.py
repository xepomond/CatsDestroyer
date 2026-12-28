"""Run: python -m unittest discover tests"""

import importlib.util
import os
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from unittest import mock

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
loader = SourceFileLoader("scanner", os.path.join(ROOT, "scanner"))
scanner = importlib.util.module_from_spec(importlib.util.spec_from_loader("scanner", loader))
loader.exec_module(scanner)


def cat(price, qty, nick="cat", coords="500 600", cat_id=None):
    return {"cat_id": cat_id, "nick": nick, "shop": "shop", "coords": coords, "price": price, "qty": qty}


def page(rows, titles=("Ник", "Кот", "Предмет", "Продажа", "Кол-во", "Покупка", "Кол-во")):
    head = "".join(f"<th> {t} <span></span></th>" for t in titles)
    body = "".join(
        f'<tr><td>{n}</td><td><a href="https://x/cats/cat/77?server=classic">{s}</a><span data-clipboard-text="1 2"></span></td><td>x</td>'
        f"<td>{p}</td><td>{q}</td><td>{bp}</td><td>{bq}</td></tr>"
        for n, s, p, q, bp, bq in rows
    )
    return f'<table id="catsTable"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


class Arbitrage(unittest.TestCase):
    def test_uses_all_profitable_cats(self):
        # Real case, "Ми Сян": the first seller has fewer units than the buyer wants
        deal = scanner.find_arbitrage([cat(270, 50), cat(294, 354), cat(300, 15)], [cat(1000, 95), cat(260, 449)])
        self.assertEqual(deal["total_profit"], 50 * 730 + 45 * 706)
        self.assertEqual(deal["capital"], 50 * 270 + 45 * 294)
        self.assertEqual(deal["executable_qty"], 95)
        self.assertEqual([c["take"] for c in deal["sellers"]], [50, 45])
        self.assertEqual(deal["pair_profit"], 36500)
        self.assertTrue(deal["is_anomaly"])

    def test_stops_where_profit_ends(self):
        deal = scanner.find_arbitrage([cat(100, 1), cat(200, 5)], [cat(150, 3)])
        self.assertEqual((deal["executable_qty"], deal["total_profit"]), (1, 50))

    def test_no_deal(self):
        self.assertIsNone(scanner.find_arbitrage([cat(100, 1)], [cat(100, 1)]))
        self.assertIsNone(scanner.find_arbitrage([], [cat(100, 1)]))
        self.assertIsNone(scanner.find_arbitrage([cat(100, 1)], []))

    def test_distance(self):
        self.assertEqual(scanner.distance("0 0", "30 40"), 50)
        self.assertIsNone(scanner.distance("", "30 40"))


class SameCat(unittest.TestCase):
    def test_finds_the_cat_that_buys_dearer_than_it_sells(self):
        sellers = [cat(90, 10, cat_id=1), cat(100, 5, "both", cat_id=2)]
        buyers = [cat(150, 3, "both", cat_id=2), cat(80, 10, cat_id=1)]
        same = scanner.find_same_cat(sellers, buyers)
        self.assertEqual((same["seller"]["nick"], same["executable_qty"], same["total_profit"]), ("both", 3, 150))

    def test_different_or_unknown_cats_do_not_count(self):
        self.assertIsNone(scanner.find_same_cat([cat(100, 5, cat_id=1)], [cat(150, 3, cat_id=2)]))
        self.assertIsNone(scanner.find_same_cat([cat(100, 5)], [cat(150, 3)]))


class Bargain(unittest.TestCase):
    def item(self, *prices):
        return {"id": 1, "name": "n", "category": "c", "icon": "i",
                "sellers": [cat(p, 1) for p in prices], "buyers": []}

    def test_two_lots_are_not_a_market(self):
        self.assertIsNone(scanner.find_bargain(self.item(5_000_000, 20_000_000), 12_500_000))

    def test_discount_from_24h_median(self):
        found = scanner.find_bargain(self.item(60_000, 90_000, 100_000, 110_000), 100_000)
        self.assertEqual((found["discount_pct"], found["next_sell"]), (40.0, 90_000))
        self.assertIsNone(scanner.find_bargain(self.item(80_000, 90_000, 100_000, 110_000), 100_000))
        self.assertIsNone(scanner.find_bargain(self.item(60_000, 90_000, 100_000, 110_000), None))


class Parsing(unittest.TestCase):
    def test_rows(self):
        sellers, buyers = scanner.parse_cats(page([
            ("a", "&gt;СКУП&lt;", "56 000", "3", "45\xa0000", "16"),
            ("b", "s", "55 000", "1", "—", "—"),
        ]))
        self.assertEqual([c["price"] for c in sellers], [55000, 56000])
        self.assertEqual([(c["price"], c["qty"], c["shop"]) for c in buyers], [(45000, 16, ">СКУП<")])
        self.assertEqual(sellers[0]["cat_id"], 77)

    def test_empty_table_is_fine_but_changed_page_is_not(self):
        self.assertEqual(scanner.parse_cats(page([])), ([], []))
        with self.assertRaises(ValueError):
            scanner.parse_cats("<html></html>")
        with self.assertRaises(ValueError):
            scanner.parse_cats(page([], ("Ник", "Кот", "Предмет", "Покупка", "Кол-во", "Продажа", "Кол-во")))


class Alerts(unittest.TestCase):
    def deal(self, sell=100, buy=200, qty=1000, shop="shop"):
        deal = scanner.find_arbitrage([cat(sell, qty, "s")], [cat(buy, qty, "b")])
        deal["sellers"][0]["shop"] = shop
        return {"id": 1, "name": "n", "category": "c", "url": "u", "same_cat": None, **deal}

    def same_cat_deal(self, extra_seller=()):
        sellers = sorted([cat(100, 1, "both", cat_id=5), *extra_seller], key=lambda c: c["price"])
        buyers = [cat(110, 100, "both", cat_id=5)]
        return {"id": 1, "name": "n", "category": "c", "url": "u",
                **scanner.find_arbitrage(sellers, buyers), "same_cat": scanner.find_same_cat(sellers, buyers)}

    def test_thresholds(self):
        with mock.patch.multiple(scanner, MIN_PROFIT_ALERT=30000, MIN_MARGIN_ALERT=3.0):
            self.assertEqual(len(scanner.collect_alerts([self.deal()], {})), 1)
            self.assertEqual(scanner.collect_alerts([self.deal(qty=10)], {}), [])
            self.assertEqual(scanner.collect_alerts([self.deal(sell=100000, buy=100100)], {}), [])

    def test_same_cat_ignores_the_threshold(self):
        with mock.patch.multiple(scanner, MIN_PROFIT_ALERT=100000, MIN_MARGIN_ALERT=0):
            alerts = scanner.collect_alerts([self.same_cat_deal()], {})
            self.assertEqual([(k, p) for k, p, _ in alerts], [("same|1|5", 10)])
            self.assertIn("ПРОФИТ В ОДНОМ КОТЕ", alerts[0][2])
            seen = {"same|1|5": {"at": "", "profit": 10}}
            self.assertEqual(scanner.collect_alerts([self.same_cat_deal()], seen), [])

    def test_same_cat_and_big_deal_are_separate_messages(self):
        with mock.patch.multiple(scanner, MIN_PROFIT_ALERT=1000, MIN_MARGIN_ALERT=0):
            deal = self.same_cat_deal([cat(10, 50, "cheap", cat_id=6)])
            self.assertEqual(len(scanner.collect_alerts([deal], {})), 2)
            # With a low threshold a deal made only of one cat must still be one message
            deal = self.same_cat_deal()
            with mock.patch.object(scanner, "MIN_PROFIT_ALERT", 1):
                self.assertEqual(len(scanner.collect_alerts([deal], {})), 1)

    def test_message_escapes_names(self):
        text = scanner.format_alert(self.deal(shop=">СКУП Т3 ТУТ<"))
        self.assertIn("«&gt;СКУП Т3 ТУТ&lt;»", text)

    def test_repeats_only_when_profit_grows(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.multiple(scanner, CACHE_FILE_PATH=os.path.join(tmp, "c.json"), TELEGRAM_BOT_TOKEN="t",
                                    TELEGRAM_CHAT_ID="c", MIN_PROFIT_ALERT=30000, MIN_MARGIN_ALERT=3.0), \
                mock.patch.object(scanner.time, "sleep"), \
                mock.patch.object(scanner, "send_telegram_message", return_value=True) as send:
            self.assertEqual(scanner.send_alerts([self.deal()]), 1)
            self.assertEqual(scanner.send_alerts([self.deal()]), 0)
            self.assertEqual(scanner.send_alerts([self.deal(buy=300)]), 1)
            self.assertEqual(send.call_count, 2)

    def test_button_falls_back_outside_private_chats(self):
        bad = mock.Mock(status_code=400, text="Bad Request: BUTTON_TYPE_INVALID")
        with mock.patch.object(scanner.requests, "post", side_effect=[bad, mock.Mock(status_code=200)]) as post:
            self.assertTrue(scanner.send_telegram_message("x", "https://example.com"))
        self.assertEqual(post.call_args.kwargs["json"]["reply_markup"]["inline_keyboard"][0][0]["url"],
                         "https://example.com")


class Main(unittest.TestCase):
    def test_failed_scan_keeps_old_site(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "data.json")
            with mock.patch.multiple(scanner, DATA_JSON_PATH=path, CACHE_FILE_PATH=os.path.join(tmp, "c.json")), \
                    mock.patch.object(scanner, "scan_item", return_value=None), \
                    self.assertRaises(SystemExit):
                scanner.main()
            self.assertEqual(os.listdir(tmp), [])


if __name__ == "__main__":
    unittest.main()
