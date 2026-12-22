# 3D & Placeholder Asset Credits — IMPULSO

> **Policy:** No procedural primitive geometry is used as the hero or coach artwork. The home hero uses a credited barbell photograph as its default poster and an optional interactive, real 360-degree gym panorama. The poster remains available on low-power devices, when `prefers-reduced-motion` is enabled, or when WebGL is unavailable.

## Target `.glb` Assets (User Drop-In, < 5 MB each)

| File name | Scene / Role | Recommended source & link | Licence | Current placeholder in repo |
|---|---|---|---|---|
| `frontend/assets3d/hero-barbell.glb` | Home hero Olympic barbell on oak/rubber lifting platform | [Poly Haven](https://polyhaven.com/models) / [ambientCG](https://ambientcg.com/) / [Sketchfab](https://sketchfab.com/) | CC0 1.0 (Poly Haven / ambientCG) or CC-BY per Sketchfab model | `frontend/assets3d/hero-barbell.jpg` (Nenad Stojkovic, [source](https://www.flickr.com/photos/nenadstojkovic/50967389772/), [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/)) |
| `frontend/assets3d/impulso-avatar-male.glb` | **IMPULSO** AI coach — male realistic avatar (Avaturn + Mixamo animations; optional TalkingHead lip-sync) | [Avaturn](https://avaturn.me/) *(requires user login)* — do **not** use Ready Player Me | Avaturn Commercial / Tier EULA (confirm before production) | `frontend/assets3d/impulso-avatar.jpg` |
| `frontend/assets3d/impulso-avatar-female.glb` | **IMPULSO** AI coach — female realistic avatar (Avaturn + Mixamo animations; optional TalkingHead lip-sync) | [Avaturn](https://avaturn.me/) *(requires user login)* — do **not** use Ready Player Me | Avaturn Commercial / Tier EULA (confirm before production) | Pending user upload (`impulso-avatar-female.jpg` or `.glb`) |
| `frontend/assets3d/room-lobby.glb` | **Lobby** mode environment (search, offers, general coaching) | [Poly Haven](https://polyhaven.com/) + [ambientCG](https://ambientcg.com/) PBR textures | CC0 1.0 (Public Domain) | `frontend/assets3d/room-lobby.jpg` |
| `frontend/assets3d/room-kitchen.glb` | **Kitchen** mode environment (diet planner & meal prep) | [Poly Haven](https://polyhaven.com/) + [ambientCG](https://ambientcg.com/) PBR textures | CC0 1.0 (Public Domain) | `frontend/assets3d/room-kitchen.jpg` |
| `frontend/assets3d/room-squat-rack.glb` | **Squat rack** mode environment (fitness planner, form, history) | [Poly Haven HDRIs](https://polyhaven.com/hdris) + [Sketchfab / Fab](https://sketchfab.com/) | CC0 1.0 / CC-BY per author | `frontend/assets3d/room-squat-rack.jpg` |
| `frontend/assets3d/room-reception.glb` | **Reception** mode environment (enquiries, renewals, invoices, support) | [Poly Haven](https://polyhaven.com/) + [ambientCG](https://ambientcg.com/) PBR textures | CC0 1.0 (Public Domain) | `frontend/assets3d/room-reception.jpg` |

## Runtime Performance & CSP Rules
- Bundled with Vite from `frontend3d/` into `frontend/dist3d/` (no inline import maps).
- The interactive home panorama is `frontend/assets3d/crossfit_gym_1k.hdr`, from [Poly Haven — Crossfit Gym](https://polyhaven.com/a/crossfit_gym), licensed [CC0 1.0](https://polyhaven.com/license). It is 1.7 MB; there is no GLB barbell model in this build.
- Pixel ratio capped at **1.5**. The panorama does not run an animation loop and stops responding while `document.hidden` is true.
- Minimal CSP additions in `app/middleware/security_headers.py`:
  - `script-src`: `'wasm-unsafe-eval'`
  - `worker-src`: `'self' blob:`
  - `connect-src`: `blob:`
- All placeholder images are served from `'self'`.
