# ERSCode

## Kernel mode is TESTING function

ERSCode (Easy Reading Syntax Code) is a simple, readable programming language designed to combine Python-like syntax with the power of C. Previously called YGFCode, it focuses on simplicity, clarity, and performance.

## Requirements

- Windows
- Python 3.8 or newer
- [Tiny C Compiler (TCC)](https://bellard.org/tcc/)


## About

ERSCode uses its own syntax and a Python-based compiler that translates ERSCode source code into C. The generated C code is then compiled using Tiny C Compiler (TCC) into a native Windows executable.

## Example

```python
inf max_hp is 100
inf hp is 75

say "HP:", hp
say "Max HP:", max_hp

if hp is less max_hp
    say "You are hurt"
otherwise
    say "Full health"
```

## Syntax

Blocks are defined by indentation. Comments start with `//`.

```python
constant SIZE 5
array nums SIZE

// fill the array and add up its values
for i 0 (SIZE - 1)
    nums[i] = i * 2
sum total nums
say "Total:", total

define function add a b
    return a + b

inf result call add 2 3
say result

ask "Your name?" name
say "Hello,", name
```

| Feature | Keywords |
|---|---|
| Variables | `inf`, `constant`, `array` |
| Input and output | `say`, `ask`, `key`, `write` |
| Conditions | `if`, `otherwise if`, `otherwise`, `and`, `or`, `not` |
| Comparisons | `is equal`, `is notequal`, `is more`, `is less`, `is moreequal`, `is lessequal` |
| Loops | `for`, `while`, `repeat`, `forever`, `down`, `break`, `continue` |
| Functions | `define function`, `call`, `return` |
| Files | `include`, `save`, `append`, `load`, `delete`, `exists` |


## Installation

1. Clone the repository.
2. Put TCC into the `tcc` folder, so that `tcc/tcc.exe` exists.
3. Add the ERSCode folder to `PATH`.

## Usage

```bash
ersc program.ers          # build program.exe
ersc --run program.ers    # build and run
```

## License

ERSCode is licensed under GNU GPL v3.0.

Tiny C Compiler is distributed under its own LGPL license.
