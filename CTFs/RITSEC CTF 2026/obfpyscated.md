# obfpyscated writeup

**category:** rev

### the setup
we get a python script called `meow.py` that looks like a huge mess of XOR operations inside an `exec()` call. the challenge also gives us a `Dockerfile` that uses `python:3.10.2-slim`. the dockerfile is actually a huge hint.

### layer 1: the print trick
whenever i see `exec(obfuscated_string)`, my first move is to swap `exec` for `print` so i can see what it's trying to run without actually running it. 

i made a quick script for this:
```python
with open('meow.py', 'r') as f:
    meow_text = f.read()

# replace the outermost exec with a print statement
exec(meow_text.replace('exec(', 'print('))
```

running this gives us the next layer of code:
```python
_=lambda:0;__=__import__('marshal').loads(b'...');_.__code__=__;_()
```

### layer 2: the bytecode trap
this part decodes some bytes and loads them directly into memory using `marshal.loads()`, then runs it.

here's the catch: python's `marshal` format changes depending on the python version. if you run this on a newer python version, it crashes with a `bad marshal data` error. this is exactly why the dockerfile was provided. we have to use python 3.10 to read the bytecode.

instead of running this unknown code (which could be malware), we can change the script to dump the payload to a text file using the `dis` module. here is the script i used in the docker container:

```python
# dumper.py
with open("meow.py", "r") as f:
    text = f.read()

script = f"""
import marshal
import dis

def capture_exec(code):
    try:
        # save the loaded bytecode to a variable instead of running it
        code_patched = code.replace('_.__code__=__;_()', 'global marshalled_code; marshalled_code = __')
        exec(code_patched, globals(), {{}})
        with open('bytecode1.dis', 'w') as out:
            dis.dis(marshalled_code, file=out)
    except Exception as e:
        print("Err:", e)

{{text.replace("exec(", "capture_exec(")}}
"""
exec(script)
```

i ran it with docker to get the disassembly:
```bash
docker run --rm -v $(pwd):/app -w /app python:3.10.2-slim python3 dumper.py
```

### stage 1: the dropper
reading through `bytecode1.dis`, i figured out what it does:
1. **networking:** it connects to `meow.sylvie.fyi` on port 443 and sends a GET request for `/static/suspicious_among_us`.
2. **decryption:** it takes the downloaded data, splits it up, and decrypts it with AES-GCM using a key hidden in the bytecode.
3. **execution:** it uses `marshal.loads()` again to run the decrypted payload.

to be safe, i wrote my own script just to do the downloading and decrypting part. instead of running the payload, i dumped it to `bytecode2.dis`. this keeps us safe from running actual malware on our pc.

```python
# decrypt_stage2.py
import urllib.request
from Crypto.Cipher import AES
import marshal, dis

# download payload
req = urllib.request.Request("https://meow.sylvie.fyi/static/suspicious_among_us", headers={"Host": "meow.sylvie.fyi"})
with urllib.request.urlopen(req) as resp:
    data = resp.read()

body = data[data.index(b'\r\n\r\n')+4:]

# split the payload
ciphertext = body[:-32]
mac_tag = body[-32:-16]
nonce = body[-16:]

# decrypt
key = b''.join((i ^ 55).to_bytes(1, 'big') for i in b'4=\xf9\xcd\x87\xd9s;P\xae5\x02\xb9\xe8dYa\xf9\xe86L\xf8$8\x01u\x8aK\x17\xdd\xd8\xe9')
cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
plaintext = cipher.decrypt_and_verify(ciphertext, mac_tag)

# dump bytecode 2
marshalled_code = marshal.loads(plaintext)
with open('bytecode2.dis', 'w') as out:
    dis.dis(marshalled_code, file=out)
```

### stage 2: the catgirl image
looking at `bytecode2.dis`, i found the actual ctf part:
1. it downloads an image from `https://meow.sylvie.fyi/static/ritsec_catgirl.png`.
2. it has a huge list of (x, y) pixel coordinates.
3. it checks your input against the RGB values of those pixels. the math is basically `char == R ^ G ^ B`. 

### the solve
now that we know the math, we can just reverse it. i downloaded the image, copied the coordinates from the bytecode dump, and calculated the flag by doing `chr(R ^ G ^ B)` for each pixel.

here is the final solve script:

```python
# solve.py
import urllib.request
import io
from PIL import Image

# download image
req = urllib.request.Request("https://meow.sylvie.fyi/static/ritsec_catgirl.png", headers={"Host": "meow.sylvie.fyi"})
with urllib.request.urlopen(req) as resp:
    data = resp.read()

body = data[data.index(b'\r\n\r\n')+4:]
body = body[body.index(b'\x89PNG'):] 

# exact list of coordinates from bytecode2.dis
coords = [(139, 766), (136, 759), (177, 440), (95, 810), (154, 479), (136, 758), (179, 439), (95, 808), (158, 456), (136, 758), (191, 551), (99, 796), (159, 522), (136, 758), (152, 485), (155, 458), (99, 796), (95, 809), (136, 758), (95, 808), (159, 522), (136, 758), (179, 439), (95, 808), (158, 456), (191, 551), (136, 758), (155, 458), (95, 808), (159, 512), (95, 809), (136, 758), (179, 439), (95, 808), (158, 456), (136, 758), (159, 512), (155, 458), (95, 808), (158, 456), (190, 496), (153, 479), (136, 758), (195, 443), (99, 796), (156, 456), (94, 810), (136, 758), (153, 470), (94, 810), (152, 485), (152, 485), (161, 450), (191, 551), (136, 758), (153, 479), (94, 810), (154, 463), (154, 464), (159, 512), (95, 810), (158, 521), (159, 522), (97, 786), (233, 533)]

img = Image.open(io.BytesIO(body))

flag = ''
for c in coords:
    r, g, b = img.getpixel(c)[:3]
    flag += chr(r ^ g ^ b)

print("flag:", flag)
```

running this gives the flag:
`RS{1f_y0u_r4n_th47_0n_y0ur_h0s7_y0u_sh0uld_m4k3_b3tter_d3cis1on5}`

**takeaway:** the flag actually makes fun of us. the challenge works exactly like real malware that downloads and runs payloads in memory. definitely a good reason not to run unknown ctf scripts directly on your main pc.
