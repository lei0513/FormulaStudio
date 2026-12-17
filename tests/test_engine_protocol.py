import unittest

from app.service import protocol


def read_all(data):
    """Return a read_exact callable over a fixed byte string, EOFError at the end."""
    state={'offset':0}
    def read_exact(size):
        start=state['offset']
        if start>=len(data):raise EOFError
        chunk=data[start:start+size]
        state['offset']=start+len(chunk)
        if len(chunk)<size:raise EOFError
        return chunk
    return read_exact


class ProtocolTests(unittest.TestCase):
    def test_frame_round_trip(self):
        message={'id':'1','method':'ping','params':{'text':'公式'}}
        encoded=protocol.encode(message)
        self.assertEqual(protocol.HEADER.unpack(encoded[:4])[0],len(encoded)-4)
        self.assertEqual(protocol.read_frame(read_all(encoded)),message)

    def test_partial_header_and_body_are_reassembled(self):
        encoded=protocol.encode({'id':'2','ok':True,'result':{'value':1}})
        chunks=[encoded[:2],encoded[2:5],encoded[5:]]
        def read_exact(size):
            data=b''
            while len(data)<size:
                if not chunks:raise EOFError
                take=min(size-len(data),len(chunks[0]))
                data+=chunks[0][:take]
                if take==len(chunks[0]):chunks.pop(0)
                else:chunks[0]=chunks[0][take:]
            return data
        self.assertEqual(protocol.read_frame(read_exact),{'id':'2','ok':True,'result':{'value':1}})

    def test_clean_end_of_stream_returns_none(self):
        self.assertIsNone(protocol.read_frame(lambda size:None))

    def test_invalid_json_and_shape_raise_protocol_error(self):
        for payload in (b'not json', b'[]', b'"text"'):
            with self.subTest(payload=payload), self.assertRaises(protocol.ProtocolError):
                protocol.decode(payload)

    def test_oversized_frame_is_rejected(self):
        header=protocol.HEADER.pack(protocol.MAX_FRAME+1)
        with self.assertRaises(protocol.ProtocolError):
            protocol.read_frame(read_all(header))

    def test_oversized_message_is_rejected_when_encoding(self):
        with self.assertRaises(protocol.ProtocolError):
            protocol.encode({'value':'x'*(protocol.MAX_FRAME+1)})

    def test_response_and_failure_shapes(self):
        self.assertEqual(protocol.response('1',{'ok':True}),{'id':'1','ok':True,'result':{'ok':True}})
        self.assertEqual(protocol.failure('2',protocol.BAD_REQUEST,'公式不能为空','detail'),{'id':'2','ok':False,'error':{'code':protocol.BAD_REQUEST,'message':'公式不能为空','detail':'detail'}})
        self.assertEqual(protocol.notification('ocr.progress',{'stage':'infer'}),{'event':'ocr.progress','data':{'stage':'infer'}})
        self.assertEqual(protocol.request('3','ping'),{'id':'3','method':'ping','params':{}})


if __name__=='__main__':
    unittest.main()
