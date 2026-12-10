## Hint 1
The service is reachable two ways: directly on port 8000 and through the edge proxy on port
8080, which is how users reach it. Watch the same stream both ways, and ask for compression
the way a browser does:
`curl -N --compressed "localhost:8000/ask/stream?question=How+long+does+the+free+trial+last"`
and the same on port 8080. One types out, the other arrives in a single burst. Without
`--compressed` both type out, which is why a quick check with curl looks fine.

## Hint 2
The service sends the events on time; the edge is holding them. It is nginx with response
compression on (`infra/nginx/default.conf`, which is not yours to change). A compressor
collects output before it emits anything unless it is told to flush. Look up how an upstream
tells nginx not to buffer a response, and compare the response headers of `/ask/stream` with
what the changelog says they used to be (`curl -s -D - -o /dev/null "localhost:8000/ask/stream?question=hi"`).

## Hint 3
nginx buffers and compresses upstream responses unless the upstream answers with
`X-Accel-Buffering: no`, which makes it pass each event through and flush the compressor.
Release 1.4.1 added that header to `/ask/stream`; the header cleanup in 1.5.0 removed it in
`assist/routes/ask.py`. Put it back on the streaming response.
