"""
WhatsApp Notification Dispatcher.
Supports Twilio WhatsApp API and interactive terminal simulation.
"""
import requests
from typing import Optional, Dict, Any
from market_agent.config import (
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_WHATSAPP_FROM,
    WHATSAPP_TO
)


class WhatsAppNotifier:
    """Dispatches market alerts to WhatsApp."""

    def __init__(
        self,
        account_sid: Optional[str] = None,
        auth_token: Optional[str] = None,
        whatsapp_from: Optional[str] = None,
        whatsapp_to: Optional[str] = None
    ):
        self.account_sid = account_sid or TWILIO_ACCOUNT_SID
        self.auth_token = auth_token or TWILIO_AUTH_TOKEN
        self.whatsapp_from = whatsapp_from or TWILIO_WHATSAPP_FROM
        self.whatsapp_to = whatsapp_to or WHATSAPP_TO

    def is_configured(self) -> bool:
        """Check if Twilio credentials are configured."""
        return bool(self.account_sid and self.auth_token and self.whatsapp_to)

    def send_message(self, text: str, recipient: Optional[str] = None) -> bool:
        """
        Sends a WhatsApp message via Twilio API.
        If credentials are not set, prints to console for simulation.
        """
        to_number = recipient or self.whatsapp_to
        if not to_number.startswith("whatsapp:"):
            to_number = f"whatsapp:{to_number}"

        if not self.is_configured():
            print(f"\n[WhatsApp Simulator Mode] Dispatched to {to_number}:\n")
            print(text)
            print("-" * 50)
            return True

        # Twilio REST API
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        data = {
            "From": self.whatsapp_from,
            "To": to_number,
            "Body": text
        }

        try:
            res = requests.post(
                url,
                data=data,
                auth=(self.account_sid, self.auth_token),
                timeout=15
            )
            if res.status_code in [200, 201]:
                print(f"WhatsApp message successfully sent to {to_number}!")
                return True
            else:
                print(f"Twilio WhatsApp error {res.status_code}: {res.text}")
                return False
        except Exception as e:
            print(f"Exception sending WhatsApp message: {e}")
            return False
