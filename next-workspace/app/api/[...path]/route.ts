import { NextRequest, NextResponse } from 'next/server';
export const dynamic = 'force-dynamic';
const MAX_BODY_BYTES = 16 * 1024;
async function readBody(request:NextRequest):Promise<ArrayBuffer|null>{
  const length=request.headers.get('content-length');
  if(length!==null&&(!/^\d+$/.test(length)||Number(length)>MAX_BODY_BYTES))return null;
  if(!request.body)return new ArrayBuffer(0);
  const reader=request.body.getReader(),chunks:Uint8Array[]=[];let size=0;
  while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>MAX_BODY_BYTES){await reader.cancel();return null}chunks.push(value)}
  const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength}return bytes.buffer;
}
async function forward(request:NextRequest,{params}:{params:Promise<{path:string[]}>}){
  const origin=request.headers.get('origin');
  if(!['GET','HEAD'].includes(request.method)&&origin){
    try{const supplied=new URL(origin),host=request.headers.get('host');if(!host||supplied.host.toLowerCase()!==host.toLowerCase()||supplied.protocol!==request.nextUrl.protocol)throw Error('origin mismatch')}
    catch{return NextResponse.json({detail:'Cross-origin writes are disabled.'},{status:403})}
  }
  const {path}=await params;
  const base=process.env.CURRENTCAST_BACKEND??'http://127.0.0.1:8765';
  const url=new URL('/api/'+path.map(encodeURIComponent).join('/'),base);
  url.search=request.nextUrl.search;
  const headers=new Headers();for(const name of ['content-type','authorization']){const value=request.headers.get(name);if(value)headers.set(name,value)}
  try{
    const body=['GET','HEAD'].includes(request.method)?undefined:await readBody(request);
    if(body===null)return NextResponse.json({detail:'Request body exceeds the 16 KiB limit.'},{status:413});
    const response=await fetch(url,{method:request.method,headers,body,cache:'no-store',redirect:'manual'});
    const output=new Headers();const type=response.headers.get('content-type');if(type)output.set('content-type',type);
    return new NextResponse(response.status===204?null:response.body,{status:response.status,headers:output});
  }catch{return NextResponse.json({detail:'The Currentcast API is unavailable.'},{status:503})}
}
export const GET=forward;export const POST=forward;export const PUT=forward;export const DELETE=forward;
