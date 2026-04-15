#!/usr/bin/env python3
"""
Webhook2Slack - Route webhooks to Slack channels
Transform and filter webhook payloads for Slack
"""
import os
import sys
import json
import re
from typing import Dict, Any, Optional, Callable
import requests

class SlackWebhook:
    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url
    
    def send(self, message: Dict[str, Any]) -> bool:
        response = requests.post(self.webhook_url, json=message)
        return response.status_code == 200
    
    def format_block(self, title: str, text: str, color: Optional[str] = None) -> Dict:
        block = {
            "blocks": [
                {
                    "type": "header",
                    "text": {"type": "plain_text", "text": title, "emoji": True}
                },
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": text}
                }
            ]
        }
        if color:
            block["attachments"] = [{"color": color, "blocks": block["blocks"]}]
            del block["blocks"]
        return block

class WebhookRouter:
    def __init__(self):
        self.routes: Dict[str, Callable] = {}
        self.slack = None
    
    def add_slack(self, webhook_url: str):
        self.slack = SlackWebhook(webhook_url)
    
    def route(self, event_type: str, handler: Callable):
        self.routes[event_type] = handler
    
    def dispatch(self, payload: Dict[str, Any]):
        event_type = payload.get('type', 'default')
        handler = self.routes.get(event_type, self._default_handler)
        message = handler(payload)
        if self.slack:
            self.slack.send(message)

    def _default_handler(self, payload: Dict[str, Any]) -> Dict:
        return {"text": json.dumps(payload, indent=2)}

# Pre-built route handlers
def github_handler(payload: Dict[str, Any]) -> Dict:
    action = payload.get('action', '')
    repo = payload.get('repository', {}).get('full_name', 'unknown')
    
    messages = {
        'push': f"🚀 Pushed to {repo}\n{payload.get('commits', [{}])[0].get('message', '')}",
        'pull_request': f"🔀 PR {action}: {payload.get('pull_request', {}).get('title', '')}",
        'issues': f"🐛 Issue {action}: {payload.get('issue', {}).get('title', '')}",
        'release': f"📦 Release {action}: {payload.get('release', {}).get('tag_name', '')}",
    }
    
    return {
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": f"github | {action}", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn", "text": messages.get(action, str(payload))}}
        ]
    }

def stripe_handler(payload: Dict[str, Any]) -> Dict:
    event_type = payload.get('type', '')
    data = payload.get('data', {}).get('object', {})
    
    messages = {
        'invoice.payment_succeeded': f"✅ Invoice paid: ${data.get('amount_due', 0)/100:.2f}",
        'invoice.payment_failed': f"❌ Invoice failed: ${data.get('amount_due', 0)/100:.2f}",
        'customer.subscription.created': f"📝 New subscription: {data.get('customer_email', '')}",
        'payment_intent.succeeded': f"💳 Payment succeeded: ${data.get('amount', 0)/100:.2f}",
    }
    
    return {
        "blocks": [
            {"type": "header", "text": {"type": "plain_text", "text": f"stripe | {event_type}", "emoji": True}},
            {"type": "section", "text": {"type": "mrkdwn", "text": messages.get(event_type, str(payload))}}
        ]
    }

def cloudwatch_handler(payload: Dict[str, Any]) -> Dict:
    alarm = payload.get('alarmName', '')
    state = payload.get('newStateValue', '')
    reason = payload.get('newStateReason', '')
    
    color = "#danger" if state == 'ALARM' else "#warning" if state == 'INSUFFICIENT_DATA' else "#good"
    
    return {
        "attachments": [{
            "color": color,
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": f"☁️ CloudWatch | {alarm}", "emoji": True}},
                {"type": "section", "text": {"type": "mrkdwn", "text": f"State: *{state}*\n{reason}"}}
            ]
        }]
    }

def pagerduty_handler(payload: Dict[str, Any]) -> Dict:
    event = payload.get('event', {})
    incident = event.get('incident', {})
    
    return {
        "attachments": [{
            "color": "#danger",
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": f"🚨 PagerDuty | {incident.get('title', '')}", "emoji": True}},
                {"type": "section", "text": {"type": "mrkdwn", "text": f"Service: {incident.get('service', {}).get('name', '')}\nStatus: {incident.get('status', '')}"}}
            ]
        }]
    }

# Main handler
def main():
    import argparse
    parser = argparse.ArgumentParser(description='Webhook to Slack router')
    parser.add_argument('--webhook-url', default=os.getenv('SLACK_WEBHOOK_URL'), help='Slack webhook URL')
    args = parser.parse_args()
    
    router = WebhookRouter()
    if args.webhook_url:
        router.add_slack(args.webhook_url)
    
    router.route('push', github_handler)
    router.route('pull_request', github_handler)
    router.route('issues', github_handler)
    router.route('release', github_handler)
    router.route('invoice.payment_succeeded', stripe_handler)
    router.route('invoice.payment_failed', stripe_handler)
    router.route('customer.subscription.created', stripe_handler)
    router.route('payment_intent.succeeded', stripe_handler)
    
    payload = json.loads(sys.stdin.read())
    router.dispatch(payload)
    print("OK")

if __name__ == "__main__":
    main()
