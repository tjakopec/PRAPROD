# ADR 0013: Razvoj na Gitea-i (ffosai), GitHub je ogledalo

Status: prihvaćena (vlasnik, 2026-12-30)

## Kontekst

Razvoj preko GitHub PR-ova tražio je vlasnikovo dopuštenje (karticu)
za svaki zapis. Gitea već radi na ffosaiju
(http://100.87.78.116:3001, samo Tailscale) s CI-jem (act runner) i
dosadašnjom sinkronizacijom GitHub → Gitea svakih 15 minuta.

## Odluka

- Razvoj, grane, PR-ovi i spajanja od sada na **Gitea-i na ffosaiju**;
  CI tamo (`.gitea/workflows/ci.yml`, testira točan commit PR-a).
- `main` se nakon zelenih testova sinkronizira na GitHub
  tjakopec/PRAPROD. GitHub je javno ogledalo, ne radno mjesto.
- Sinkronizacija `/opt/gitea/sync-praprod.sh` (cron 15 min, flock):
  samo fast-forward u oba smjera, nikad force, nikad merge commit iz
  sinkronizacije (nema petlje):
  - GitHub ispred → ff na Gitea-u;
  - Gitea ispred → na GitHub samo ako je CI za taj commit zelen
    (Gitea Actions API), push preko SSH deploy ključa
    (`/opt/gitea/github-deploy`, privatni samo na ffosaiju, 600;
    javni ključ vlasnik jednom dodaje u GitHub repo Settings →
    Deploy keys s pravom pisanja);
  - razilaženje → log i stop, čovjek odlučuje.
- Tajne (Gitea admin, deploy ključ) samo na poslužitelju
  (`/etc/praprod/gitea-admin.env`, `/opt/gitea/`), nikad u repo.
- Deploy na ffosai i dalje ciljano, bez restarta stroja; ne
  prepisivati necommitani rad u `/opt/praprod/repo`.
