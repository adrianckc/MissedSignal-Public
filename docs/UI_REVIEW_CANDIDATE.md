# Replay UI review for v1.1.0

Base: 62e0a0721015140ece2ae9b5a4f163abc98c57c2. Initial review candidate 7ca03398987d430804735a2e4e44b65d4951fb92 was evaluated before the formal v1.1.0 label update.

The detection pipeline keeps the selected run and its baseline/trial distinction visible. A modeled match is not a recorded alert. Evidence search filters display by reference or missing field; the keyboard-focusable horizontal table preserves actual timestamp strings on narrow screens. No change to analysis, event-window semantics, alerts or outputs.

Synthetic 01 Late arrival full exported findings before/after SHA-256 ea1ca4f69926c82da05ee645362a317e0ab8aeaa08596c36b06674a6190ba995. Windows local verification: 199 regression tests, complete existing browser suite, both PDF and offline demo checks, 1440/768/390 px interaction. Corrected narrow table word breaking after visual inspection, then retested. New persistent assertions in smoke.py.

Reference-only Open UI [Linear](https://github.com/21ar/open-ui/blob/0893fb620189901d166da397217be5c59f8223b1/guides/references/1379141033/DESIGN.md) and [Superlist](https://github.com/21ar/open-ui/blob/0893fb620189901d166da397217be5c59f8223b1/guides/references/1374177408/DESIGN.md) informed stable anchor and clear/search interactions. No external media or code copied. No production data, no new engine dependencies.
