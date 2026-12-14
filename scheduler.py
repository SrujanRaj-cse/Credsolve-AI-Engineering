"""Local in-app follow-ups; deliberately sends no email, chat, or external requests."""
from datetime import datetime, timezone
import json, time

def _message(c,cid,title,body,at):
    # Deduplicate identical follow-ups for 24 hours per case and title.
    recent=c.execute("SELECT 1 FROM events WHERE case_id=? AND kind='scheduler_follow_up' AND title=? AND created>? LIMIT 1",(cid,title,at-86400)).fetchone()
    if recent:return False
    c.execute('INSERT INTO messages(case_id,role,author,body,created) VALUES(?,?,?,?,?)',(cid,'agent','ResolveDesk scheduler',body,at))
    c.execute('INSERT INTO events(case_id,kind,title,detail,actor,created) VALUES(?,?,?,?,?,?)',(cid,'scheduler_follow_up',title,body,'scheduler',at))
    return True

def tick(connection, at=None):
    """Run one deterministic scheduler pass and return the number of new follow-ups."""
    at=at or time.time(); created=0
    cases=connection.execute('SELECT * FROM cases').fetchall()
    for case in cases:
        cid=case['id']
        if case['status']=='awaiting_approval' and at-case['updated']>=86400:
            created+=_message(connection,cid,'PRD approval reminder','The PRD is awaiting stakeholder review. Please approve it or add feedback in the case.',at)
        tickets=connection.execute("SELECT * FROM tickets WHERE case_id=? AND status!='done'",(cid,)).fetchall()
        for ticket in tickets:
            due=ticket['due_date']
            if due:
                try: overdue=datetime.strptime(due,'%Y-%m-%d').date() < datetime.fromtimestamp(at,timezone.utc).date()
                except ValueError: overdue=False
                if overdue:
                    blockers=json.loads(ticket['blockers'])
                    note='Past due: '+due
                    if note not in blockers:blockers.append(note)
                    connection.execute("UPDATE tickets SET status='blocked',blockers=?,updated=? WHERE id=?",(json.dumps(blockers),at,ticket['id']))
                    connection.execute("UPDATE artifacts SET status='blocked' WHERE case_id=? AND kind='ticket' AND json_extract(payload,'$.ticket_id')=?",(cid,ticket['id']))
                    created+=_message(connection,cid,f"Ticket {ticket['id']} overdue",f"Ticket owner {ticket['owner']} has an overdue item (due {due}). It is marked blocked; review blockers and update the requester.",at)
        delivered=connection.execute("SELECT created FROM events WHERE case_id=? AND kind='delivery' ORDER BY id DESC LIMIT 1",(cid,)).fetchone()
        if delivered and case['status']=='in_progress' and at-delivered['created']>=86400:
            created+=_message(connection,cid,'Requester validation reminder','A fix or ticket was recorded as delivered. Case owner: please validate the outcome or report what remains unresolved.',at)
    return created
