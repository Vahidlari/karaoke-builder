# S6: lyrics on guests' phones

- QR code on the TV start screen (Q shows or hides it). No app; the phone's browser opens a page.
- Current and next line with the TV's word highlighting, direction and countdown. Follows play, pause,
  seek, song changes and lyrics delay. "Waiting for the next song" between songs.
- TV publishes its position once a second and on changes; phones poll twice a second and animate between.
- Other devices reach only /phone, and lyrics only with a token that changes at each start. No audio,
  nothing writable. Plain HTTP on the home Wi-Fi.
- Limits: a phone screen may lock (no wake lock without HTTPS); guest networks, firewall or VPN can block.
- Built on `main`.
