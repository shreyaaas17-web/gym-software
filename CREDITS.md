# 3D & Placeholder Asset Credits — IMPULSO AI Coach

> **Policy:** No procedural primitive geometry is used for the IMPULSO AI coach avatar or the four room environments. Until real `.glb` models are dropped into `frontend/assets3d/`, the UI renders high-resolution still placeholder images in `frontend/assets3d/` and automatically falls back to them when WebGL is unavailable, `prefers-reduced-motion` is enabled, or the device has low graphics capability.

## Target `.glb` Assets (User Drop-In)

Keep every `.glb` file **under 5 MB** (Draco/meshopt compressed with PBR textures baked at 1K). Drop them into `frontend/assets3d/` using the exact filenames below:

| File name | Role / Room | Recommended source & link | Licence | Status in repo |
|---|---|---|---|---|
| `frontend/assets3d/impulso-avatar.glb` | **IMPULSO** AI coach avatar (rigged humanoid, waist-up camera) | [Avaturn](https://avaturn.me/) *(requires user login to export `.glb`)* — or any CC0/CC-BY rigged fitness coach avatar from [Sketchfab / Fab](https://sketchfab.com/) | Avaturn Commercial / Tier EULA (confirm before production); CC0/CC-BY per chosen Sketchfab model | Still placeholder: `frontend/assets3d/impulso-avatar.jpg` |
| `frontend/assets3d/room-lobby.glb` | **Lobby** mode environment (general chat, gym search, offers) | [Poly Haven](https://polyhaven.com/) HDRI / modular interior models + [ambientCG](https://ambientcg.com/) PBR textures | CC0 1.0 (Public Domain) | Still placeholder: `frontend/assets3d/room-lobby.jpg` |
| `frontend/assets3d/room-kitchen.glb` | **Kitchen** mode environment (diet planner & meal prep) | [Poly Haven](https://polyhaven.com/) kitchen props & HDRI + [ambientCG](https://ambientcg.com/) stone/wood PBR textures | CC0 1.0 (Public Domain) | Still placeholder: `frontend/assets3d/room-kitchen.jpg` |
| `frontend/assets3d/room-squat-rack.glb` | **Squat rack** mode environment (fitness planner, form cues, history) | [Poly Haven — Gym 01 / CrossFit Gym HDRI](https://polyhaven.com/hdris) + gym equipment model from [Sketchfab / Fab](https://sketchfab.com/) | CC0 1.0 (Poly Haven) / CC-BY per Sketchfab author | Still placeholder: `frontend/assets3d/room-squat-rack.jpg` |
| `frontend/assets3d/room-reception.glb` | **Reception** mode environment (enquiries, renewals, invoices, support) | [Poly Haven](https://polyhaven.com/) interior desk/props + [ambientCG](https://ambientcg.com/) oak/concrete PBR textures | CC0 1.0 (Public Domain) | Still placeholder: `frontend/assets3d/room-reception.jpg` |

## Still Placeholder Images

All placeholder stills live in `frontend/assets3d/` and are served from `'self'` (no external CDN or CSP changes required):

- `frontend/assets3d/impulso-avatar.jpg` — placeholder portrait for **IMPULSO** (AI coach)
- `frontend/assets3d/room-lobby.jpg` — placeholder backdrop for **Lobby** mode
- `frontend/assets3d/room-kitchen.jpg` — placeholder backdrop for **Kitchen** mode
- `frontend/assets3d/room-squat-rack.jpg` — placeholder backdrop for **Squat rack** mode
- `frontend/assets3d/room-reception.jpg` — placeholder backdrop for **Reception** mode

## Runtime Performance Rules

When `.glb` models are added:
- Pixel ratio capped at **1.5** (`Math.min(window.devicePixelRatio || 1, 1.5)`).
- Render loop pauses automatically when the tab/document is hidden (`visibilitychange`) or the stage leaves view.
- Static placeholder images are used automatically on weak/low-memory devices, when `prefers-reduced-motion: reduce` is active, or when WebGL is unavailable.
