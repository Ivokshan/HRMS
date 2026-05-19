from django.core.mail.backends.console import EmailBackend as ConsoleEmailBackend


class ReadableConsoleEmailBackend(ConsoleEmailBackend):
    def write_message(self, message):
        mime_message = message.message()
        subject = mime_message.get("Subject", "")
        from_email = mime_message.get("From", "")
        to_emails = mime_message.get("To", "")

        payload = mime_message.get_payload()
        if isinstance(payload, list):
            body = "\n\n".join(
                part.get_payload(decode=True).decode(
                    part.get_content_charset() or "utf-8",
                    errors="replace",
                )
                for part in payload
            )
        else:
            body = mime_message.get_payload(decode=True)
            if isinstance(body, bytes):
                body = body.decode(
                    mime_message.get_content_charset() or "utf-8",
                    errors="replace",
                )
            elif body is None:
                body = str(payload)

        self.stream.write(f"Subject: {subject}\n")
        self.stream.write(f"From: {from_email}\n")
        self.stream.write(f"To: {to_emails}\n\n")
        self.stream.write(f"{body}\n")
        self.stream.write("-" * 79)
        self.stream.write("\n")
