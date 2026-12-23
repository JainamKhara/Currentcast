import type { Metadata } from 'next';
import './globals.css';
const origin=process.env.NEXT_PUBLIC_SITE_ORIGIN;
export const metadata:Metadata={metadataBase:new URL(origin||'http://127.0.0.1:3001'),title:'Currentcast · Research workspace',description:'Historical electricity demand forecasting and evaluation.',openGraph:{type:'website',title:'Currentcast · Research workspace',description:'Explore historical electricity demand, forecasting baselines and uncertainty.'},twitter:{card:'summary_large_image',title:'Currentcast · Research workspace',description:'Explore historical electricity demand, forecasting baselines and uncertainty.'}};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>}
