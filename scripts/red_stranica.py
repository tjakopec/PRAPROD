"""Red poslova snimki/Lighthousea po stranici (ADR 0092).

Posao se preuzima FOR UPDATE SKIP LOCKED (više instanci bez duplikata,
FIFO po pobiranju pa stranici), greška se ponavlja najviše 3 puta
(odgoda 1 h pa 6 h), zatim je završna ('failed') s razlogom — nalaz se
zapiše i ide se dalje. Zaglavljeni 'running' bez heartbeat-a dulje od
20 min vraća se u red (ili u 'failed' ako je potrošio pokušaje).
"""
MAX_POKUSAJA = 3
ODGODE_SATI = (1, 6)  # nakon 1. i 2. pokušaja; 3. je završan

_STUPCI = {"snimke": ("job_screenshots", "screenshot_scope"),
           "lighthouse": ("job_lighthouse", "lighthouse_scope")}


def odgoda_sati(pokusaji):
    """Odgoda nakon neuspjelog pokušaja; None = završna greška."""
    if pokusaji >= MAX_POKUSAJA:
        return None
    return ODGODE_SATI[pokusaji - 1]


def preuzmi(conn, vrsta, limit):
    """Preuzmi do limit poslova; vraća mete s job_id i attempts."""
    stupac, opseg = _STUPCI[vrsta]
    # Oporavak zaglavljenih: worker pao usred posla.
    conn.execute(
        "UPDATE page_job SET status = CASE WHEN attempts >= %s "
        "THEN 'failed' ELSE 'queued' END, next_attempt_at = now(), "
        "last_error = CASE WHEN attempts >= %s THEN "
        "'worker bez heartbeat-a 20 min' ELSE last_error END, "
        "updated_at = now() WHERE kind = %s AND status = 'running' "
        "AND heartbeat_at < now() - interval '20 minutes'",
        (MAX_POKUSAJA, MAX_POKUSAJA, vrsta))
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
                  AND j2.next_attempt_at <= now()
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
    conn.execute("UPDATE page_job SET heartbeat_at=now() WHERE id=%s",
                 (job_id,))


def zavrsi(conn, meta, uspjeh, razlog=""):
    """Zatvori posao: done, odgođeno ponavljanje ili završna greška."""
    if uspjeh:
        conn.execute(
            "UPDATE page_job SET status='done', last_error='', "
            "updated_at=now() WHERE id=%s", (meta["job_id"],))
        return "done"
    odgoda = odgoda_sati(meta["attempts"])
    if odgoda is None:
        conn.execute(
            "UPDATE page_job SET status='failed', last_error=%s, "
            "updated_at=now() WHERE id=%s",
            (razlog[:500], meta["job_id"]))
        return "failed"
    conn.execute(
        "UPDATE page_job SET status='queued', "
        "next_attempt_at=now() + make_interval(hours=%s), "
        "last_error=%s, updated_at=now() WHERE id=%s",
        (odgoda, razlog[:500], meta["job_id"]))
    return "queued"
