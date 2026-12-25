"""Talking to other programs over D-Bus. Many questions are sent before the first answer is read, so a whole window is read in moments."""
from itertools import islice
import time
from jeepney import DBusAddress,HeaderFields,MessageType,new_method_call
from jeepney.io.blocking import open_dbus_connection


class Wrong(OSError):
    pass


class Bus:
    def __init__(self,where="SESSION",patience=1.2):
        self.patience,self.early = patience,{}
        try:
            self.line = open_dbus_connection(bus=where)
        except Exception as exc:
            raise Wrong(f"no message bus: {exc}") from None

    def many(self,asks,until=None):
        """Answers to [(name, path, interface, method, signature, values)], None for each that failed."""
        asks,out,at = iter(asks),[],0
        while True:
            some = list(islice(asks,250))
            if not some:
                return out
            waiting = {}
            try:
                for name,path,face,method,sign,values in some:
                    serial = next(self.line.outgoing_serial)
                    waiting[serial] = at
                    at += 1
                    out.append(None)
                    self.line.send(new_method_call(DBusAddress(path,name,face),method,sign or None,tuple(values)),serial=serial)
                end = time.monotonic()+self.patience
                while waiting:
                    message = self.line.receive(timeout=max(.01,min(end,until or end)-time.monotonic()))
                    if message.header.message_type not in (MessageType.method_return,MessageType.error):
                        continue
                    spot = waiting.pop(message.header.fields.get(HeaderFields.reply_serial),None)
                    if spot is not None and message.header.message_type==MessageType.method_return:
                        out[spot] = message.body[0] if message.body else True
            except TimeoutError:
                if until and time.monotonic()>=until or all(v is None for v in out[-len(some):]):
                    raise Wrong("the other program does not answer") from None
            except (ConnectionError,EOFError,ValueError) as exc:
                raise Wrong(str(exc)) from None

    def ask(self,name,path,face,method,sign="",*values):
        return self.many([(name,path,face,method,sign,values)])[0]

    def get(self,name,path,face,what):
        got = self.ask(name,path,"org.freedesktop.DBus.Properties","Get","ss",face,what)
        return got[1] if got else None

    def put(self,name,path,face,what,sign,value):
        return self.ask(name,path,"org.freedesktop.DBus.Properties","Set","ssv",face,what,(sign,value))

    def close(self):
        self.line.close()
