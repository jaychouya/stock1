#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import unittest

from api.dingtalk_router import DingTalkCommandHandler


class StubDataAgent:
    def collect_market_data(self):
        return {
            "hot_sectors": [
                {"name": "AI算力", "change": 4.56},
                {"name": "新能源", "change": 3.21},
            ],
            "capital_flow": {
                "northbound_in": 12.34,
                "main_net_in": 8.76,
            },
        }


class StubTechnicalAgent:
    def __init__(self):
        self.watch_list = [
            {"code": "002594", "name": "比亚迪", "price": 0.0},
        ]

    def analyze_stock(self, stock):
        return {
            "code": stock["code"],
            "name": stock["name"],
            "price": 233.50,
            "change_percent": 2.18,
            "signal": "买入",
            "score": 8.6,
            "indicators": {
                "macd": "金叉",
                "kdj": "向上",
                "rsi": 61.2,
            },
        }


class StubTradeAgent:
    def __init__(self):
        self.balance = 1000000.0
        self.last_order = None
        self.positions_data = {
            "002594": {
                "symbol": "002594",
                "name": "比亚迪",
                "quantity": 500,
                "entry_price": 220.0,
                "current_price": 233.5,
            }
        }

    def get_positions(self):
        return {
            "balance": self.balance,
            "total_value": 1016750.0,
            "positions": self.positions_data,
        }

    def place_order(self, order):
        self.last_order = order
        return {
            "order_id": "ORD123456",
            "status": "filled",
            **order,
        }


class DingTalkCommandHandlerTest(unittest.TestCase):
    def setUp(self):
        self.data_agent = StubDataAgent()
        self.technical_agent = StubTechnicalAgent()
        self.trade_agent = StubTradeAgent()
        self.handler = DingTalkCommandHandler(
            self.data_agent,
            self.technical_agent,
            self.trade_agent,
            config_path="not_exists.json",
        )

    def test_help_command(self):
        result = self.handler.handle({"text": {"content": "帮助"}})
        self.assertIn("支持的指令", result["content"])
        self.assertFalse(result["sent"])

    def test_hotspot_command(self):
        result = self.handler.handle({"text": {"content": "今天有什么热点？"}})
        self.assertIn("今日市场热点", result["content"])
        self.assertIn("AI算力", result["content"])

    def test_analysis_command(self):
        result = self.handler.handle({"text": {"content": "帮我分析002594"}})
        self.assertIn("个股分析 002594 比亚迪", result["content"])
        self.assertIn("买入", result["content"])

    def test_natural_language_analysis_command(self):
        result = self.handler.handle({"text": {"content": "帮我看看002594现在怎么样"}})
        self.assertIn("个股分析 002594 比亚迪", result["content"])

    def test_symbol_only_defaults_to_analysis(self):
        result = self.handler.handle({"text": {"content": "002594"}})
        self.assertIn("个股分析 002594 比亚迪", result["content"])

    def test_natural_language_positions_command(self):
        result = self.handler.handle({"text": {"content": "我现在仓位和资产情况如何"}})
        self.assertIn("当前持仓", result["content"])

    def test_buy_command(self):
        result = self.handler.handle({"text": {"content": "买入 002594 10%"}})
        self.assertIn("买入已提交", result["content"])
        self.assertEqual(self.trade_agent.last_order["quantity"], 400)

    def test_session_webhook_is_preferred(self):
        calls = {}

        def fake_send_reply(webhook, content):
            calls["webhook"] = webhook
            calls["content"] = content
            return True

        self.handler.send_reply = fake_send_reply
        result = self.handler.handle(
            {
                "text": {"content": "状态"},
                "sessionWebhook": "https://example.com/session-webhook",
            }
        )

        self.assertTrue(result["sent"])
        self.assertEqual(calls["webhook"], "https://example.com/session-webhook")
        self.assertIn("系统状态", calls["content"])


if __name__ == "__main__":
    unittest.main()
