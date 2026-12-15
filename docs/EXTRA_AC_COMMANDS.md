# Extra AC commands (local Fujitsu AR-RFF2J)

For an air conditioner set to local protocol `fujitsu_arrff2j`, the integration adds five
buttons next to the climate entity. They are the commands the ESPHome `fujitsu_arrff2j`
climate (Seeed Xiao IR controller) offers that Nature Remo's built-in appliance does not:

| Button | What it sends |
|--------|---------------|
| High power (ハイパワー) | the 5-byte toggle `00 08 08 9C 63`. Refused while the AC is off. |
| Fan only (送風) | a state frame with mode byte `0xC0` and the climate's temperature, fan and swing |
| Mild dry (控えめ除湿) | a dry frame with the mild-dry footer bit; switches the AC on if needed |
| Swing horizontal | the current state with louvre swing horizontal |
| Swing both ways | the current state with louvre swing both ways |

Buttons send through the climate entity (local API only, no cloud fallback). The climate
entity's own commands and modes are unchanged. After fan only or mild dry it gains the
attributes `last_extra` and `extra_mode` (the climate card cannot show fan only); any
normal climate command clears `extra_mode`.

One encoder (`ir/fujitsu_arrff2j.py`, with `ir/extras.py` on top) defines every frame.
`tests/data/xiao_arrff2j_golden.txt` holds frames produced by the ESPHome component's own C++;
the tests compare the encoder with them (the full 37,120-frame matrix matched with 0 differences).
