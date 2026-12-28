"""AquaVista email service.

Keeps SMTP/email logic out of app.py.
HTML email designs live in templates/emails/.
"""

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from flask import render_template


def _send_email(to_email, subject, template_name, context, text_body):
    """Render an HTML email template and send it through SMTP."""

    html_body = render_template(
        f"emails/{template_name}",
        **context,
    )

    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = os.environ.get("SMTP_EMAIL", "")
    message["To"] = to_email

    message.attach(
        MIMEText(text_body, "plain", "utf-8")
    )
    message.attach(
        MIMEText(html_body, "html", "utf-8")
    )

    smtp_host = os.environ.get("SMTP_HOST", "")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_email = os.environ.get("SMTP_EMAIL", "")
    smtp_password = os.environ.get("SMTP_PASSWORD", "")

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.starttls()
        server.login(smtp_email, smtp_password)
        server.send_message(message)


def send_booking_confirmation_email(booking):
    """Send booking confirmation as a digital receipt."""

    text_body = (
        f"AquaVista Booking Confirmation\n\n"
        f"Booking ID: {booking['booking_code']}\n"
        f"Name: {booking['full_name']}\n"
        f"Visit Date: {booking['visit_date']}\n"
        f"Ticket: {booking['ticket_label']}\n"
        f"Quantity: {booking['quantity']}\n"
        f"Total: {booking['total_price']} USD\n\n"
        f"Payment is made at the park entrance.\n"
    )

    _send_email(
        to_email=booking["email"],
        subject=f"AquaVista Booking Confirmation - {booking['booking_code']}",
        template_name="booking_confirmation.html",
        context={"booking": booking},
        text_body=text_body,
    )


def send_adoption_confirmation_email(adoption):
    """Send confirmation that an adoption request was received."""

    created_at = adoption.get("created_at")
    date_text = created_at.strftime("%Y-%m-%d") if created_at else ""

    text_body = (
        f"AquaVista Adoption Request Received\n\n"
        f"Adoption Code: {adoption['adoption_code']}\n"
        f"Adopter: {adoption['adopter_name']}\n"
        f"Animal: {adoption['animal_name_en']} — {adoption['animal_name_ar']}\n"
        f"Adoption Level: {adoption['adoption_level']}\n"
        f"Price: {adoption['price']} USD\n"
        f"Date: {date_text}\n\n"
        f"Your symbolic adoption request has been received and is pending review.\n"
        f"Symbolic adoption does not mean ownership or transfer of the animal.\n"
    )

    _send_email(
        to_email=adoption["email"],
        subject=f"AquaVista Adoption Request - {adoption['adoption_code']}",
        template_name="adoption_confirmation.html",
        context={"adoption": adoption},
        text_body=text_body,
    )
