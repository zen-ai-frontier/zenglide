"""Saved keys, one for each AI service, in the Mac's Keychain, for this user only."""
import ctypes as c

NAME = "Zenglide/OpenRouter"
P,N = c.c_void_p,c.c_uint32
api = c.CDLL("/System/Library/Frameworks/Security.framework/Security")
core = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
api.SecKeychainAddGenericPassword.argtypes = [P,N,c.c_char_p,N,c.c_char_p,N,c.c_char_p,P]
api.SecKeychainFindGenericPassword.argtypes = [P,N,c.c_char_p,N,c.c_char_p,P,P,P]
api.SecKeychainItemModifyAttributesAndData.argtypes = [P,P,N,c.c_char_p]
api.SecKeychainItemDelete.argtypes = [P]
api.SecKeychainItemFreeContent.argtypes = [P,P]
core.CFRelease.argtypes = [P]
USER = b"zenglide"


def label(service):
    """Where the key of a service is kept."""
    return NAME if service=="openrouter" else "Zenglide/"+service


def find(name,read=False):
    """(item, secret), or (None, None)."""
    item,size,data,where = P(),N(),P(),name.encode()
    if api.SecKeychainFindGenericPassword(None,len(where),where,len(USER),USER,c.byref(size) if read else None,c.byref(data) if read else None,c.byref(item)):
        return None,None
    got = c.string_at(data,size.value).decode("utf-8") if read else None
    if read:
        api.SecKeychainItemFreeContent(None,data)
    return item,got


def save(secret,name=NAME):
    where,data = name.encode(),secret.encode("utf-8")
    item,_ = find(name)
    if item:
        wrong = api.SecKeychainItemModifyAttributesAndData(item,None,len(data),data)
        core.CFRelease(item)
    else:
        wrong = api.SecKeychainAddGenericPassword(None,len(where),where,len(USER),USER,len(data),data,None)
    if wrong:
        raise RuntimeError("The Keychain could not save the key")


def load(name=NAME):
    item,secret = find(name,True)
    if item:
        core.CFRelease(item)
    return secret


def delete(name=NAME):
    item,_ = find(name)
    if item:
        api.SecKeychainItemDelete(item)
        core.CFRelease(item)
