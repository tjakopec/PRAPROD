"""Red poslova snimki/Lighthousea po stranici (ADR 0092, 0105).

Posao se preuzima FOR UPDATE SKIP LOCKED (više instanci bez duplikata,
FIFO po pobiranju pa stranici). Greška je odmah završna ('failed') s
razlogom: bez odgode i bez ponovnog pokušaja u istom pobiranju.
Zaglavljeni 'running' bez heartbeat-a zaustavlja nadzor zaglavljenih
poslova, također bez ponovnog pokušaja.
"""

_STUPCI = {"snimke": ("job_screenshots", "screenshot_scope"),
           "lighthouse": ("job_lighthouse", "lighthouse_scope")}


def preuzmi(conn, vrsta, limit):
    """Preuzmi do limit poslova; vraća mete s job_id i attempts."""
    stupac, opseg = _STUPCI[vrsta]
    mete = conn.execute(
        f"""UPDATE page_job j SET status='running',
                attempts=j.attempts+1, heartbeat_at=now(),
                updated_at=now()
            FROM page p
            JOIN crawling_domain cd ON cd.id=p.crawling_domain_id
            JOIN crawling c ON c.id=cd.crawling_id
                AND c.{stupac} AND c.status NOT IN ('paused','draft')
            JOIN domain_history dh ON dh.id=cd.domain_history_id
            JOIN domains d ON d.id=dh.domain_id
            WHERE j.id IN (
                SELECT j2.id FROM page_job j2
                JOIN page p2 ON p2.id=j2.page_id
                JOIN crawling_domain cd2
                    ON cd2.id=p2.crawling_domain_id
                JOIN crawling c2 ON c2.id=cd2.crawling_id
                    AND c2.{stupac}
                    AND c2.status NOT IN ('paused','draft')
                WHERE j2.kind=%s AND j2.status='queued'
                  AND p2.status_code=200 AND p2.robots_allowed
                  AND (c2.{opseg}='sve' OR p2.level=1)
                ORDER BY j2.crawling_id, j2.page_id
                FOR UPDATE OF j2 SKIP LOCKED LIMIT %s)
              AND p.id=j.page_id
            RETURNING j.id AS job_id, j.attempts, p.id AS page_id,
                      p.url, d.domainname AS domena,
                      c.id AS crawling_id""",
        (vrsta, int(limit))).fetchall()
    conn.commit()
    return mete


def heartbeat(conn, job_id):
    conn.execute(
        "UPDATE page_job SET heartbeat_at=now(), updated_at=now() "
        "WHERE id=%s AND status='running'", (job_id,))


def zavrsi(conn, meta, uspjeh, razlog=""):
    """Zatvori posao: done ili odmah završna greška (ADR 0105).

    Ako je nadzor posao već zaustavio kao zaglavljen, kasni rezultat
    workera ne prepisuje završnu grešku.
    """
    if uspjeh:
        cur = conn.execute(
            "UPDATE page_job SET status='done', last_error='', "
            "heartbeat_at=NULL, updated_at=now() "
            "WHERE id=%s AND status='running'", (meta["job_id"],))
        return "done" if cur.rowcount else "failed"
    cur = conn.execute(
        "UPDATE page_job SET status='failed', last_error=%s, "
        "heartbeat_at=NULL, updated_at=now() "
        "WHERE id=%s AND status='running'",
        (razlog[:500], meta["job_id"]))
    return "failed"
