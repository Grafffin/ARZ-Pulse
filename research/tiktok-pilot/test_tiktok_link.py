from tiktok_link import normalize
v=normalize('https://www.tiktok.com/@scout2015/video/6718335390845095173?_t=tracking&_r=1')
assert v['url']=='https://www.tiktok.com/@scout2015/video/6718335390845095173'
assert v['embed_url']=='https://www.tiktok.com/player/v1/6718335390845095173?autoplay=0&controls=1'
assert v['status']=='unverified_manual' and not v['automatic_fetch']
p=normalize('https://tiktok.com/@Arizona_Online');assert p['remote_id']=='arizona_online' and p['embed_url'] is None
for value in ['https://vm.tiktok.com/abc','http://www.tiktok.com/@aabb','https://tiktok.com.evil.example/@scout2015','https://tiktok.com@evil.example/@aabb','https://www.tiktok.com/@x/video/123','https://www.tiktok.com/@aabb/video/6718335390845095173?url=evil','https://www.tiktok.com/@aabb#fragment','https://www.tiktok.com/@aabb/video/6718335390845095173/../../','https://www.tiktok.com/@aabb\n']:
 try:normalize(value);assert False,value
 except ValueError:pass
print('PASS canonical public link, strict host/ID, no shortened redirects, remove tracking, opt-in player, no network/authorization')
