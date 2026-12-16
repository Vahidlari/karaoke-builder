# S6 verification

## scripts/verify.sh S6 (2026-12-17)
All checks passed; 505 tests passed; S2, S4 and later step checks passed; PASS: S6.

## Changed test
`test_every_real_route_refuses_other_devices` now excepts the three `/phone` routes (A11) and asserts that
they are the only public ones.

## Headless Chrome, made-up 30 s song, TV and phone-sized windows on this Mac
- QR code and address on the start screen; hidden once playing; Q shows it again.
- Phone: waiting before the start, countdown, lines, pause stands still, seek while paused, waiting after
  the TV page closed.
- Word-by-word fill matched the TV (largest difference about 0.14 of one word, just after a seek).

## Human check
Not done: two real phones on the home Wi-Fi. No real phone or other device has connected yet.
