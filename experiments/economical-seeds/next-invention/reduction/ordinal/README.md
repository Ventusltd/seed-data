# Fixed-point phase transfer to COSMIC and KUIPER

The candidate computes the high word of a product modulo 2^64. It can compute a **placement phase** for a bounded local ordinal. The global address still has to retain all its bits. The existing viewers use a different phase law, and the candidate would change some rendered positions.

[Prior fixed-point source](https://github.com/Ventusltd/particle-physics-drawing-engine/blob/34153fcbd5e91e4aead765fba9e9d0cac1ebf5ec/measurements/exactness.mjs#L53-L55) · [COSMIC prefix lookup and leaf position](https://github.com/Ventusltd/cosmic/blob/dbe20b06c1ac107e902b93354f8e8a37b0462ad0/index.html#L483-L528) · [KUIPER address and silence resolver](https://github.com/Ventusltd/kuiper-belt/blob/f7a4cb9e3a764a72b7133bb275bb5387ea083be2/tools/key.py#L68-L105)

| Pinned address domain | Count or maximum span | Width or fit |
| --- | ---: | --- |
| COSMIC estate and direct COSMIC Kuiper view | 37,929,011,953 addresses | 36 bits |
| Largest direct leaf in the COSMIC Kuiper view, globalgrid2050 | 35,561,117,636 local addresses | 36 bits |
| All 5,054 commits in that selected COSMIC repository shard | 33,722,484 maximum local count | Each fits uint32 |
| COSMIC wafer including all dies | 67,518,045,832 area ordinals | 36 bits |
| All 97 explicitly placed COSMIC wafer dies | 858,000,000 maximum local count | Each fits uint32 |
| KUIPER chronological wafer | 116,449,247,985 addresses | 37 bits |
| All 16,774 KUIPER chronological commit spans | 43,049,077 maximum local count | Each fits uint32 |

A count of 2^32 fits as a **local** range because its last zero-based address is 2^32−1. The local offset and the global beginning of its span can require different widths. KUIPER's chronological wafer includes **18,908,364,000 deliberate unissued keys**.

## Tested boundaries

- The intact particle limb closure, **500 bytes** from STARS tablet 6082, matched a BigInt high-word reference at selected actual trailing offsets and at 2^32−1. The checked uint32 interface rejects wider full addresses.
- A candidate extension adds the contribution of the high 32 bits of the key. It matched the high-word reference at the global upper bounds and at 2^64−1. For a key with words h and l and a multiplier with words c and d, the high word is hi32(l × d) + lo32(l × c) + lo32(h × d) modulo 2^32. The remaining term begins at bit 64. The arithmetic result is still a 32-bit phase word.
- COSMIC direct-view offsets 15 and 4,294,967,311 in the same repository have the same legacy phase and distinct radii. KUIPER keys 5,681,913,256 and 9,976,880,552 belong to different commits and have the same legacy phase. KUIPER keys 0 and 4,294,967,296 also have equal phase, with one issued key and one deliberate silence gap. Low-word narrowing would lose address semantics.
- Changing the law would relocate existing positions. At an unseeded offset of 3, the existing low-word calculation gives 3668340011 and the proposed high-word calculation gives 3668340012. COSMIC's wafer uses explicit die geometry and a separate rectangular point sequence. Its die widths alone provide no reason to change those rules.
- The first 64 chronological commit intervals did not expose a pair of distinct issued keys with equal legacy phase. Sampling 64 evenly spaced intervals supplied both actual witnesses.

The first transfer opportunity is a separately named high-word phase contract. Address allocation, commit resolution, silence gaps, legacy coordinates, viewport rendering and inverse hit tests retain their own contracts. This probe establishes CPU arithmetic and index witnesses. GPU times, visual compatibility and memory savings were unmeasured.

## Reproduce

Use Node.js and local Git checkouts containing the three revisions recorded in [the receipt](transfer.receipt.json).

    node transfer.mjs COSMIC_CHECKOUT KUIPER_BELT_CHECKOUT PARTICLE_CHECKOUT

The probe reads twelve pinned blobs totaling **984,457 bytes**. It verifies the particle blob and checks the manifest totals against compact indexes. It opens no full source estate, runs no model and uses no GPU. The receipt appends same-blob Modular Star evidence from a separate targeted, read-only lookup. [Proof program](transfer.mjs) · [Proof receipt](transfer.receipt.json)
