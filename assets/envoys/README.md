# Diplomatic scenes

The 13 silent clips depict the civilizations of *Age of the Stars*. The
existing portraits guided new chamber artwork generated with OpenAI tools.
Individual character rigs and lighting were rendered offline for the game.
Each clip uses the civilization ID as its filename.

The clips use H.264 in MP4 at 24 frames per second with keyframes every
48 frames. Each file contains three independent sequences.

| Frames, inclusive | Duration | Movement |
| --- | --- | --- |
| 0–143 | 6 seconds | Idle loop |
| 144–191 | 2 seconds | Positive reaction |
| 192–239 | 2 seconds | Negative reaction |

The Kharuun scene is 1536 × 1024. The other scenes are 768 × 512.
The game draws the projected planetary system, atmospheric effects, traffic,
relation lighting, captions and controls at display resolution.

The active encounter owns one decoder. Disabling **Animated effects** holds
the first frame. If PyAV or the clip is missing, the game uses the existing
portrait. The campaign stores treaties and first contact as before. Playback
state stays in the user interface.
