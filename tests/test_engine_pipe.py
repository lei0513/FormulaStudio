import unittest
from uuid import uuid4

from app.service import pipe
from app.service import protocol


@unittest.skipUnless(pipe.WINDOWS, '命名管道仅支持 Windows')
class PipeTransportTests(unittest.TestCase):
    def start(self, handler, max_connections=4):
        name=pipe.default_pipe_name()+'-test-'+uuid4().hex
        server=pipe.PipeServer(name,handler,max_connections)
        server.start()
        self.addCleanup(server.stop)
        return server,name

    def test_request_round_trip_and_notification(self):
        handled=[]
        def handler(connection,message):
            handled.append(message)
            connection.send(protocol.response(message['id'],{'method':message['method'],'params':message.get('params')}))
        _,name=self.start(handler)
        client=pipe.PipeClient(name,connect_timeout=5)
        self.addCleanup(client.close)
        self.assertEqual(client.request('ping',{'value':1},timeout=5),{'method':'ping','params':{'value':1}})
        self.assertEqual(handled[0]['method'],'ping')
        self.assertEqual(client.notifications.qsize(),0)

    def test_broadcast_reaches_connected_client(self):
        def handler(connection,message):
            connection.send(protocol.response(message['id'],{'ok':True}))
        server,name=self.start(handler)
        client=pipe.PipeClient(name,connect_timeout=5)
        self.addCleanup(client.close)
        client.request('hello',{},timeout=5)
        server.broadcast(protocol.notification('ocr.result',{'blocks':[]}))
        message=client.notifications.get(timeout=5)
        self.assertEqual(message['event'],'ocr.result')
        self.assertEqual(message['data'],{'blocks':[]})

    def test_error_response_raises_remote_error(self):
        def handler(connection,message):
            connection.send(protocol.failure(message['id'],protocol.BAD_REQUEST,'公式不能为空','detail'))
        _,name=self.start(handler)
        client=pipe.PipeClient(name,connect_timeout=5)
        self.addCleanup(client.close)
        with self.assertRaises(pipe.RemoteError) as caught:
            client.request('convert.to_mathml',{'formulas':[]},timeout=5)
        self.assertEqual(caught.exception.code,protocol.BAD_REQUEST)
        self.assertEqual(caught.exception.detail,'detail')

    def test_connection_limit_rejects_extra_client(self):
        def handler(connection,message):
            connection.send(protocol.response(message['id'],{'ok':True}))
        server,name=self.start(handler,max_connections=1)
        first=pipe.PipeClient(name,connect_timeout=5)
        self.addCleanup(first.close)
        first.request('ping',{},timeout=5)
        second=pipe.PipeClient(name,connect_timeout=5)
        self.addCleanup(second.close)
        with self.assertRaises((ConnectionError,TimeoutError)):
            second.request('ping',{},timeout=2)


if __name__=='__main__':
    unittest.main()
