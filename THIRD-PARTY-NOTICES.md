# Third-party notices

blood-lore is under the MIT License (see `LICENSE`). It binds the C API of Lore, which is a separate
work with its own license.

## Lore

- Project: [EpicGames/lore](https://github.com/EpicGames/lore), version 0.16.0
- License: MIT
- Copyright (c) 2026 Epic Games, Inc.

`lore/capi.blood` and the event tags in `lore/events.blood` declare functions, structures and constants
from Lore's `lore.h`. No Lore source or binary is in this repository. `fetch-lore.sh` downloads the
official release, and puts Lore's own `LICENSE.txt` and `THIRD-PARTY-NOTICES.txt` beside the library in
`lore/vendor/`. Anything that ships `liblore.dylib` has to ship those two files with it.

Lore's license:

> MIT License
>
> Copyright (c) 2026 Epic Games, Inc.
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
> associated documentation files (the "Software"), to deal in the Software without restriction, including
> without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
> following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial
> portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT
> LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO
> EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
> IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
> USE OR OTHER DEALINGS IN THE SOFTWARE.
