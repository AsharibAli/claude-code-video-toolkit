# Character finishes under moving lights

The first dialogue rig used one colour per slot. The metal trim and rubber joints had the same surface response. To keep earlier takes reproducible, opt in with new FBX slot names. The editor connects linear base colour, metallic and roughness separately for these slots. The palette lives in [performer.py](../../../lib/unreal_studio/performer.py).

| Slots | Intended use |
|---|---|
| SatinBrass, WornCopper | Warm bezels and moving joints |
| CreamEnamel, SeaEnamel, AmberEnamel | Painted shells |
| RubberSeal, DarkGlass | Matte gaskets and opaque face panels |
| LensBlue, LensGold | Coloured irises |

PilotLight, PinLight, Twilight and RainSilver are emissive slots. Reserve the bright ones for small details. DarkGlass is opaque. Surface values are constant across each slot. Model edge wear separately. A metal part needs something bright to reflect.

## Compare one decision at a time

- Start from the approved action and the same source interval. Compare head, hand, partner and prop positions before importing. When the shot starts mid-action keep the correct source offset and leave a closing key.
- Use the existing camera and lights for a control. Check a close view of the eyes and a wide view of the support during the approach, hold and release. A still frame at contact can hide a clipped trajectory.
- Try a broader practical light on the same saved cast. A point light accepts an optional `source_radius` in centimetres from 0 to 1000. This sets the emitter size. Leave it out to restore the default zero after a wider source. Keep the emitter away from the geometry.
- Check catchlights, dark seals, thin trim and eyelid motion in the encoded movie. Compare the same frames without sound before watching the scene with its original mix.

For example, the following light can be added to a primitive stage.

```json
{"Key":{"type":"light","position":[-98,-53,137],"intensity":1.25,"color":[1,0.53,0.26],"source_radius":22}}
```

The example imports a single cast per blank worker. Material assets are cached by label. Use a fresh project for changed definitions and keep the original export with its receipts. The offline tests use a mock editor to check material connections, slot names and light resets. Only a live render can establish the appearance.
