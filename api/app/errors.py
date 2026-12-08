class DomainError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message

def require(condition, message, code='CONFLICT', status=409):
    if not condition:
        raise DomainError(status, code, message)

def entity(store, kind, key):
    result=store.get(kind,key)
    require(result is not None, '记录不存在', 'NOT_FOUND',404)
    return result

def expected(item, version):
    require(item['version']==version,'版本已更新，请刷新')
