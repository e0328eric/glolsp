# Glosso language server

`glolsp` is a stdio LSP server written in Glosso. It imports the standard
`Glosso` module and calls `libglosso` through its C ABI for compiler tokens, type checking, import
resolution, reflection, generated source, and compile-time evaluation.
Diagnostics come from the actual compiler, including UTF-16 locations and
related source information. No compiler subprocess is needed at runtime.

## Build and run

Build with a Glosso compiler whose SDK includes the static `libglosso.a`:

```sh
~/.local/glosso/bin/glosso compile first.glo --cache-dir=build/cache
build/glolsp --stdio
```

`src/glosso.glo` imports `#export "Glosso"(IS_STATIC = true);`, so libglosso
is linked into the executable from the compiling compiler's SDK
(`<sdk>/libglosso.a`, `<sdk>/lib/libglosso.a`, or a checkout's
`build/libglosso/libglosso.a`). `./build.exe install` and `./build.exe publish`
put the archive at the prefix root with the compiler and std of the same
build; in a checkout, build it with `./build.exe libglosso`. The compiler, standard library, and `libglosso.a` must come from the
same build: the archive is the frontend the server checks with, and an older
one rejects newer syntax. The build warns when the archive is older than the
compiler running it. For a custom installation prefix, use
`<prefix>/bin/glosso`. For development with adjacent source checkouts:

```sh
(cd ../glosso && ./build.exe libglosso)
../glosso/build/bin/glosso compile first.glo --cache-dir=build/cache
GLOSSO_STD="$PWD/../glosso/std" build/glolsp --stdio
```

`first.glo` supports `build` (default), `install`, `run`, `test`, and `help`, following
`--`. Build artifacts and caches live under `build/`. Tests need Python 3,
without third-party packages. The compiler's bounds and overflow guards remain
enabled. Standard modules are read from the Glosso installation, defaulting to
`$HOME/.local/glosso/std`. No Clang resource headers are bundled: Bindgen uses
the C compiler built into libglosso, which carries its own `stddef.h` and other
builtin headers. The executable is the whole runtime. It can be moved, copied,
and launched from any working directory, and needs the installed Glosso
standard library but neither a shared libglosso nor the compiler executable.
Like other Glosso programs it uses the system C library; where the host has no
standard glibc loader, such as NixOS, Glosso links it against the SDK's.
Rebuild to update the linked frontend.

To build and install into `$HOME/.local/glolsp`:

```sh
glosso compile first.glo -- install
~/.local/glolsp/bin/glolsp --stdio
```

Use `glosso compile first.glo -- install --prefix /path/to/glolsp` for another destination.
Installation copies the executable into `bin/`, preserving its permissions, and
replaces an existing one only once the copy is complete. Windows uses
`%USERPROFILE%` for the default home directory. Run `install` again to update.
A default user install also creates
`get_config_dir()/glolsp/config.toml` from `config.example.toml` if it is missing,
preserving any existing configuration. An explicit `--prefix` install leaves
user configuration alone. Earlier versions installed `share/` (a shared
libglosso and Clang headers) beside `bin/`; it is no longer used and can be
deleted.

Configure your editor with the absolute executable path, the `glosso` language
identifier, and `*.glo` files. Launch the executable directly: the build script
prints build progress, whereas the server reserves stdout for LSP frames.
The executable accepts `--stdio`, `--version`, and `--help`. Other `--` flags,
such as `--clientProcessId=N`, are ignored with a warning on stderr.
To put it on `PATH`, copy it or link it, for example
`ln -s ~/.local/glolsp/bin/glolsp ~/.local/bin/glolsp`.
Restart the editor's LSP client after installing an update.

## Editor features

- Full/incremental text synchronization with UTF-16 and CRLF positions. A
  position past the end of a line means the end of that line, and a line past
  the last one means the end of the document.
- Push/pull compiler diagnostics, in-memory import overlays, and related locations.
  Clients that support pull diagnostics and `workspace/diagnostic/refresh` get
  pulled diagnostics only, with a refresh after each check; other clients get
  pushed diagnostics only, so no editor shows a diagnostic twice.
- Completion, hover, definition, type definition, references, highlights, and rename.
- Document/workspace symbols, folding, semantic highlighting, and signature help.
- Inlay hints, selection ranges, import links, spelling/import quick fixes.
- Hierarchical document symbols nest parameters, locals, fields and nested
  declarations under the declaration that contains them; clients without
  hierarchy support receive a flat list. `workspace/symbol` returns at most 500
  matches.
- Import quick fixes name standard-library and import-path modules by module
  name, suggest the file whose `#insert` generates a declaration, and offer only
  module-name imports in untitled buffers.
- Current declaration syntax: union tag types and variant tags
  (`union u8 { Eof :: 0; Ident: str :: 7; Plus; }`), whose hover and outline
  show each variant's payload and tag; `#align N` and `#align size_of(T)` on
  structs and variables, including `x: s64 #align 64 = 1`; `#callconv(.Name)`
  on procedures and procedure types, with the calling conventions completed
  after `#callconv(.` and `Va_List(.`; and typed array literals such as
  `Pair.[...]` and `[2]s32.[...]`, whose elements take the element type.
- Compiler-token-preserving document formatting that keeps the file's line
  endings and byte order mark, single blank lines, trailing comments, constructs
  written on one line, and the spacing that `?` and user-defined operators
  depend on.

Import completion lists standard modules after `#import ` and inside quoted
paths, including incomplete strings. Before the opening quote, accepting a
module inserts the quotes as well. Incomplete directives remain editable and
report compiler diagnostics without terminating the server.
`(#import "kit.glo").` completes the names of that module, whose own names do not
become plain names of the file. The list of an import limits what it offers:
`{ Point }` to those names, `#import,hide "kit.glo" { Point };` to the others.
Definition, references and rename reach the names in such a list.

Navigation and completion combine an error-tolerant Glosso parser with checked
facts from libglosso. Compiler-generated top-level functions, constants, globals,
and types participate in completion, hover, signatures, references and definition
navigation, including imports and aliases. Compiler-selected callees and inferred
local types refine the editor index. Generated structure members also support
completion and type definition. Partial compiler facts remain usable when another
function has an error.

Definitions open the generated source when the compiler can materialize it;
otherwise they point to the original `#insert`. Rename is rejected when the
declaration or any reference lies in a generated file or in the installed
standard library: change the generating source instead of modifying a cache
artifact. Ordinary source rename retains lexical shadowing and workspace edits,
and refuses a new name that would capture or shadow existing uses.
Navigation also accepts a cursor placed just after an identifier.

Bare field names opened by `using` parameters (including `using #self`,
`using *#self` and either `using`/`noalias` order) and block-scoped `using`
statements on a struct or struct pointer resolve to the struct's fields for
completion, hover, definition, references and rename. As in the compiler, the
procedure's locals and top-level values take precedence, the latest `using`
wins, and nested procedures do not inherit their parent's `using`s.
Local procedures and lambdas see the procedures and types of enclosing blocks,
but not the enclosing procedure's variables, parameters or value constants.
A local is not visible in its own initializer.

The snapshot is not a complete compiler semantic graph. Generated symbols can be unavailable when lexing/parsing fails before checking.
Statement-local generated bindings, audience-restricted exports, and some generic/typeclass projections
still rely on the fallback index. Ambiguous compiler facts are omitted.

Open buffers override disk, including dependencies and files that have not been
saved. Changing or closing a buffer refreshes dependent diagnostics. Watched
files and workspace-folder changes update the index. Relative `#import` paths,
module directories, and additional import search roots are supported. Like
`glosso compile`, module names such as `#import "Foo"` are searched only in the
standard library and `importPaths`, not in workspace folders; set
`rootsAsModulePaths` to `true` to also search the workspace folders. The server
does not run a workspace's `first.glo` to discover configuration.
By default it indexes opened files and their dependencies. Set `scanWorkspace`
to `true` to include unopened, unrelated files in workspace symbols and references;
this synchronous scan can delay requests in large repositories. `maxFiles`
limits only files discovered by scanning and dependency loading; opened buffers,
the prelude and generated sources are always admitted. Untitled buffers are
checked through a temporary overlay path, where relative imports do not resolve;
documents whose URI has no file path are not checked. Files below a workspace
folder opened through a symbolic link keep the editor's spelling of their path.

## Configuration

User configuration is read at startup from `get_config_dir()/glolsp/config.toml`,
using Glosso's `File_System/Directory` API. On Linux this is
`$XDG_CONFIG_HOME/glolsp/config.toml`, or `$HOME/.config/glolsp/config.toml` when
the XDG override is unset. Copy `config.example.toml` there and set:

```toml
compiler_path = "~/.local/glosso/bin/glosso"
```

The path names the Glosso executable. Its installation supplies `../std` relative
to `bin/`; development executables at `<checkout>/build/bin/glosso` use
`<checkout>/std`. Symlinks are resolved, `~/` expands to the home directory, and
relative paths are based on the configuration file's directory. Restart the LSP
client after changing the file. Analysis continues to use the linked-in
`libglosso`; the configured compiler executable is not launched. Keep the
frontend and selected standard library from matching Glosso builds.
Malformed configuration is reported on stderr and falls back to the default,
except that [compile-time host access](#compile-time-host-access) is then off.

Use these `initializationOptions`:

```json
{
    "stdPath": "/absolute/path/to/glosso/std",
    "importPaths": ["/absolute/path/to/project/modules"],
    "scanWorkspace": false,
    "maxFiles": 4096,
    "rootsAsModulePaths": false,
    "comptimeStepLimit": 2097152,
    "comptimeHostAccess": true
}
```

A project can carry its own settings in `glofmt.toml` at a workspace root:

```toml
std_path = "../glosso/std"              # or compiler_path = "../glosso/build/bin/glosso"
module_path = ["."]                     # a string or an array of strings
```

`module_path` adds `#import` search directories, like `add_module_path` in a
build script or `--module-path` on the command line. They are searched after
`importPaths` and before the workspace roots of `rootsAsModulePaths`, and import
completion, links and quick fixes use them too. `std_path` names a standard
library directly; `compiler_path` selects an installation's library as in
`config.toml`, and `std_path` wins when both are set. Paths follow the
`config.toml` rules, based on the directory of `glofmt.toml`. Each workspace
folder contributes its module paths in folder order, and the first folder that
selects a library supplies it. The file is reread when workspace folders change
and when the client reports a change to it (the server registers a
`**/glofmt.toml` watcher when the client allows dynamic registration); otherwise
restart the client. Arrays must be written on one line. Malformed settings are
reported on stderr and ignored; paths that do not exist are reported but kept.

Standard-library precedence is `stdPath`, `GLOSSO_STD`, the project's
`glofmt.toml`, the installation selected by `compiler_path` in `config.toml`,
then `$HOME/.local/glosso/std` (the standard library's home-directory query
supplies the platform equivalent on Windows).
Import completion and compiler diagnostics use this same directory.
`comptimeStepLimit` counts the loop iterations and procedure calls of one
compile-time evaluation, as `GLOSSO_COMPTIME_STEP_LIMIT` does for
`glosso compile`, and has its default; zero means unlimited. Normal compiler I/O is captured inside libglosso so a Glosso
`print` at compile time cannot break JSON-RPC framing. At startup the server
also moves its LSP streams to private handles, so compile-time code and
subprocesses read an empty standard input (`/dev/null` or `NUL`) and their
standard output goes to stderr; on Windows this also covers the C runtime's
descriptors 0 and 1. Messages up to 64 MiB are accepted; larger ones,
or ones with a non-UTF-8 `charset`, are skipped with a note on stderr and a
`null`-id error, and a malformed header stops the server with the reason on
stderr. Failed analysis includes
captured stdout and stderr in its first diagnostic, limited to 16 KiB per stream.
Bindgen and library lookup use the SDK beside the selected standard library.
By default compilation has the same host I/O/FFI semantics as the compiler, and
native calls are not interrupted by the iteration budget.
Nested builds, such as `compile_file` in a build script's `#comptime`, need the
code-generation driver and are not run: compile-time evaluation stops at the
call, and libglosso's refusal is not reported as a diagnostic. libglosso's C
compiler has no code generator either, so compile-time native C builds
(`compile_c_archive`, which std `Gui` and `Lua` run when imported) fail in the
editor although `glosso compile` runs them. That failure is reported as
information that says so, not as an error, and diagnostics after it may be
missing.

### Compile-time host access

Checking a file runs its compile-time code, as `glosso compile` does, so opening
a file in the editor can run shell commands and write files that the file or one
of its imports names. To read code that you do not trust, turn this off in
`config.toml`:

```toml
comptime_host_access = false
```

or with the initialization option `"comptimeHostAccess": false`. Either one turns
it off, and neither turns it on again where the other is `false`: some editors
take initialization options from a file in the project. `glofmt.toml` has no such
key. Both default to `true`, and a value that is not a boolean counts as `false`.
Restart the LSP client after changing it.

With the access off, compile-time code can still print, read the clock and
random numbers, and generate source. Files, processes, the environment, the
network, C functions and build services are refused, as with
`glosso compile --no-comptime-host-access`. A refusal is reported as information
at the code that asked for it, not as an error, since `glosso compile` runs it.
What needed the result is then missing: declarations that `Bindgen` generates
from a header are unknown, which is an error where they are used. `Gui`, `Lua`
and `Glosso` build C or look for a library where they are imported, so a file
that imports one has such a report on its first line; the rest of the file is
still checked.

### Checking in the background

Analysis uses the compiler's program roots: project functions are checked even
when unused, and imported standard-library bodies are checked on demand.
Compiler analysis runs on a background worker with a 256 MiB stack, like the
compiler's own frontend thread. Completion, navigation and other
read-only features use the current document index while checking is in progress;
completion reports `isIncomplete` until checked facts arrive. Diagnostics and
rename wait for the current compiler snapshot without blocking other requests.
Edits coalesce while the worker is busy, and results from obsolete input revisions
are discarded. Pending requests support cancellation; shutdown does not wait for
compile-time I/O. Repeated requests do not reevaluate compile-time code.
Source edits, imported buffer changes, watched files and configuration changes
invalidate snapshots and generated bindings. Clients that support refresh requests
receive updated semantic tokens and inlay hints when checking finishes.
External files read by compile-time code need an editor file-change notification
or a source edit to refresh the snapshot. The next analysis creates a fresh
compiler context; there is no cancellation of an in-progress native call yet.

## Tests

```sh
~/.local/glosso/bin/glosso compile first.glo --cache-dir=build/cache -- test
python3 tests/compiler_lsp.py --server build/glolsp
python3 tests/regress_server.py --server build/glolsp
```

The suites check with the default std, `$HOME/.local/glosso/std`, which must
match the linked `libglosso.a`. With a Glosso checkout's compiler, point
`GLOSSO_STD` at that checkout's `std`; `config_lsp.py` also copies it into its
fixture installations:

```sh
GLOSSO_STD="$PWD/../glosso/std" ../glosso/build/bin/glosso compile first.glo \
    --cache-dir=build/cache -- test
```

Measure open, edit, and completion latency against a real project with:

```sh
python3 tests/performance_lsp.py ../focus-glosso/main.glo --server build/glolsp
```

The benchmark sends edits as unsaved overlays, leaves project files unchanged,
and prints timings and medians as JSON lines, including completion while initial
and edited diagnostics are pending. Use `--root` if the entry file is
below the workspace root, or `--iterations` to change the number of edits.

Seven native Glosso suites cover syntax, tokens, layout, protocol, workspace
ownership, and navigation analysis. The stdio suites exercise editing, rename,
imports, completion, formatting, and lifecycle behavior. `compiler_lsp.py`
checks compile-time failure/insertion, captured failure output and locations,
native C builds reported as information, step limits, UTF-16
incremental edits, unsaved dependency changes, and restoring disk on close. It
also checks generated APIs, import visibility, snapshot invalidation, compiler
inference, generated-rename rejection, incomplete-directive recovery, and avoiding
repeated compile-time I/O. The integration suite checks diagnostics and standard
module completion with default editor initialization in the actual checkout.
`config_lsp.py` checks TOML configuration, XDG paths, compiler symlinks, relative
paths, installation layouts, Bindgen headers and libraries from the selected SDK,
override precedence, and invalid configuration. The `regress_*.py` suites
(server, workspace, analysis, syntax)
pin fixed bugs: framing and position edge cases, file identity and limits,
rename and scoping rules, and lexer/parser recovery and formatting.

`src/worker.glo` owns the input and compiler workers; the main event loop alone
updates the workspace. `src/compiler.glo` owns the libglosso snapshots and applies
generated namespaces and checked facts. `language.glo` consumes compiler tokens;
`syntax.glo`, `model.glo`, `workspace.glo`, `analysis.glo`, and
`ide.glo` maintain the editor index. `server.glo` and `protocol.glo` handle LSP.

On Linux, `python3 tests/standalone.py` copies the executable alone into a
temporary directory, starts it from an unrelated working directory with
`GLOSSO_STD` unset, checks that no shared libglosso is loaded, and runs the
compiler/LSP suite, Bindgen included, using the default installed std.
Pass `--compiler /path/to/glosso` to test installation and reinstallation over a
read-only executable into a temporary prefix with spaces, that the prefix holds
only `bin/glolsp`, and then the same checks after moving the prefix.
