# Marauder Matchup Writeup

## Challenge idea

The description says the enemy ship got a head start **one before us**.  
That strongly hints their PID is probably **our PID - 1**.

So the plan became:

1. understand the VM input format
2. print our PID
3. kill `pid - 1`

---

## Step 1: figure out the VM format

I started with a harmless local test using only `getpid`.

```python
import struct, sys
payload = struct.pack("<I", 0) + bytes([
    2, 0,   # OP_SVC getpid
    1       # OP_RETURN
])
sys.stdout.buffer.write(payload)
```

Local output:

```text
interpreting

0000 OP_SVC           getpid
        [ 86255 ]
0002 OP_RETURN
86255
end
```

From this I understood:

- first 4 bytes = constant count
- then constants
- then 1-byte opcodes
- `RETURN` ends the interpreter

---

## Step 2: test more opcodes

I tested `print_arg` too:

```text
interpreting

0000 OP_SVC           getpid
        [ 88741 ]
0002 OP_SVC           print_arg
88741

0004 OP_RETURN
0
end
```

So `print_arg` prints the value on stack.

I also tested `OP_EXEC_FILE` :

```text
interpreting

0000 OP_EXEC_FILE     /tmp/89142
```

It blocked there, so that opcode switches input to `/tmp/<pid>`.

---

## Step 3: wrong attempts

At first I tried the usual lazy idea: `kill(-1)` / `kill(0)`.  
Bad idea. One local test logged me out of my machine, so I stopped doing that.

Then on remote I tried extra instructions after `kill`, like:

- `kill(3) ; return`
- `kill(3) ; exec_file`
- `kill(3) ; poll ; return`

All of them only gave:

```text
interpreting
```

and then EOF.

That was the important clue: **after kill, extra instructions were hurting the solve path**.

---

## Step 4: find our remote PID

I used a very small recon payload:

```python
import struct
payload = struct.pack("<I", 0) + bytes([
    2, 0,   # getpid
    2, 2    # print_arg
])
```

Remote output:

```text
interpreting

0000 OP_SVC           getpid
        [ 4 ]
0002 OP_SVC           print_arg
4
```

So our PID was **4**.

From the challenge text, enemy PID should be **3**.

---

## Step 5: final payload

The correct solve was just:

- push constant `3`
- call `kill`

Nothing extra.

```python
import socket, struct, re, time

HOST = "marauder.ctf.ritsec.club"
PORT = 1112

def pack_prog(consts, code):
    blob = struct.pack("<I", len(consts))
    for x in consts:
        blob += struct.pack("<d", float(x))
    blob += bytes(code)
    return blob

payload = pack_prog([3], [
    0, 0,   # OP_CONSTANT 0 -> 3
    2, 1    # OP_SVC kill
])

with socket.create_connection((HOST, PORT), timeout=5) as s:
    s.settimeout(5)
    print(s.recv(4096).decode("latin1", errors="replace"), end="")
    s.sendall(payload)

    out = b""
    end = time.time() + 5
    while time.time() < end:
        try:
            chunk = s.recv(4096)
            if not chunk:
                break
            print(chunk.decode("latin1", errors="replace"), end="")
            out += chunk
        except socket.timeout:
            continue

m = re.search(rb'RS\{[\w!?:]*\}', out)
if m:
    print("\nFLAG =", m.group(0).decode())
```

Output:

```text
[dbg] payload: 01000000000000000000084000000201
[dbg] banner:
interpreting
[dbg] chunk:

[dbg] chunk:

[dbg] chunk:

0000
[dbg] chunk:
OP_CONSTANT         0 '
[dbg] chunk:
3
[dbg] chunk:
'
        [ 3 ]
0002 OP_SVC           kill
[dbg] chunk:

[dbg] chunk:
0004
[dbg] chunk:
RS{gr4pp1ing_m4r4ud3r5}

[dbg] EOF
```

---

## Flag

```text
RS{gr4pp1ing_m4r4ud3r5}
```

## Final note

Main trap here was overthinking after `kill`.  
The challenge wanted the simplest thing:

- get our PID
- infer enemy is one less
- kill that PID
- let the service print the flag
