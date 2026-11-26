class CollisionDetector:
    def detect(self, files_touched: list[str], in_progress_tickets: list) -> list[str]:
        claimed = set()
        for ticket in in_progress_tickets:
            if ticket.files_touched:
                claimed.update(ticket.files_touched)
        return [f for f in files_touched if f in claimed]
