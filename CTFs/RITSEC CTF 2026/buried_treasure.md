o# Buried Treasure

## Overview
We get an ELF binary named `buried_treasure`. Running `file` or `strings` shows it's packed. 

Looking at it statically, it contains a payload that it decrypts using a repeating XOR key, writes to memory via `memfd_create`, and executes using `execve`. 

Turns out this nesting repeats 422 times. Writing a static unpacker is tedious. Instead of dealing with all that, we can just let it run and dump the final unpacked payload directly from memory.

## Dynamic Dump

Since it asks for the flag at the end, it'll eventually stop unpacking and block on a `read()`. We can just run it, wait for the prompt, and dump it.

### Step 1: Run it
```bash
./buried_treasure
```
Let it grind through the layers until you see:
```text
Please enter the flag: 
```

### Step 2: Dump the binary
Open a second terminal. Because `execve` clears the original command name, `pidof buried_treasure` won't work. 

How do we actually find it then? Since we know it's unpacking itself into memory via `memfd_create`, we can search our running processes for binaries executing directly out of an in-memory file descriptor:
```bash
lsof | grep "memfd" 
```
Alternatively, if you run the program through `strace ./buried_treasure`, you'd see the final execution call looks something like `execve("/proc/self/fd/3", ...)`. This causes the process to literally rename itself to just `3` in the process list!

Knowing this, we can grab its exact process ID simply by searching for the process mapped to `3`:
```bash
pid=$(pgrep -x 3 | head -n 1)
```
We can pull the unwrapped binary straight from `/proc/<PID>/exe`:

```bash
cp /proc/$pid/exe final.elf
```
You can now kill the original program. 

### Step 3: Reversing the flag checker
Load `final.elf` into IDA/Ghidra. Because the binary is heavily stripped and compiled with TinyGo, you won't immediately see a nice `main` function in the function list. 

How do we find the relevant code? 
1. Open the Strings view (`Shift+F12` in IDA or Search -> For Strings in Ghidra).
2. Search for the text `enter the flag` or `Wrong flag!`.
*(Note: If IDA's auto-analysis mangles the text into an array of 64-bit integers and hides the text, you can do a Binary Search (`Alt+B`) for the hex values `65 6E 74 65 72 20 74 68 65` instead)*
3. Double-click the string and press `x` (Find Cross-References) to see where in the code it's being used. 

This will drop you straight into the main validation function (e.g., `sub_202D0B`). Looking around this function, we find the core loop that validates our 36-character input:

```c
  if ( v35 == 36 ) // v35 is the length of our input
  {
    v36 = 38;      // Initial value for our addition
    v37 = 13;      // Initial value for our multiplier
    while ( v36 != 74 ) // Loops 36 times (starts at 38, goes to 73)
    {
      // Validate the math: (v36 + v37 * input_char) == off_200168[v36]
      if ( (v36 + v37 * (unsigned __int8)v30[v36 - 38]) != off_200168[v36] )
        sub_203132(); // Prints failure and exits!
      
      v38 = v36 - 36 + 1;
      ++v36;          // Increments by 1 each loop
      v37 += 13;      // Increments by 13 each loop
      
      if ( v38 == 38 ) // Success condition!
      {
        *(_QWORD *)sub_202BEC(8) = '\nD: woem'; // "meow :D\n"
        __asm { syscall; LINUX - sys_write }
        sub_2020B3(1);
      }
    }
  }
```

Breaking this down into simple math:
* Our input string is `v30`. The loop extracts each character via `v30[v36 - 38]`.
* `v36` starts at 38 and increases by 1 each iteration. Let's call this `r12` in our solver.
* `v37` starts at 13 and increases by 13 each iteration. Let's call this `r13` in our solver.
* The check verifies that `v36 + (v37 * char)` equals a target value.
* The target value is fetched from an array: `off_200168[v36]`. Since `v36` starts at 38, it fetches the first expected value from `off_200168[38]`. 

If we check the array pointer in the binary, `0x200168 + (38 * 8)` points directly to address `0x200298` (which is offset `0x298` relative into the `.rodata` section in our dumped file).

### Step 4: Solve script
The math is just `expected_val = (flag_char * r13) + r12`, so to get the flag we do `flag_char = (expected_val - r12) // r13`. 

Here's a quick script to dump the array and reverse the math:

```python
import struct

with open('final.elf', 'rb') as f:
    f.seek(0x298)
    data = f.read(36 * 8)

expected = struct.unpack('<36Q', data)

flag = bytearray()
for i in range(36):
    r12 = 38 + i
    r13 = 13 * (i + 1)
    
    c = (expected[i] - r12) // r13
    flag.append(c)

print(flag.decode())
```

Running it gives the flag:
`RS{0k4y_i_th1nk_th47s_3n0ugh_l4y3rs}`
