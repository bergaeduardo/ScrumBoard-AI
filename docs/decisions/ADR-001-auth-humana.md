# ADR-001: Auth humana — EdDSA + JWKS

**Estado:** Aceptado  
**Fecha:** 2026-12-01  
**Decisor:** Eduardo Berga

## Decisión
La auth humana usa el plugin JWT de Better Auth con **EdDSA + JWKS**.
La API verifica tokens con la clave pública (JWKS cacheado, rotación por `kid`).
La API NO almacena `BETTER_AUTH_SECRET`.

## Consecuencias
- Se elimina `_verify_hs256_jwt` del código de producción.
- `jwks_auth.py` queda como dead-code y puede eliminarse.
- El lifespan guard rechaza arranque si falta config JWKS/issuer/audience en `APP_ENV=production`.
