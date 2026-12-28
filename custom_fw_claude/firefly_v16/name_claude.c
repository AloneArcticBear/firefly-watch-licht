/* #claude  Prueft name_ok am Mac gegen eine zweite, anders gebaute Rechnung: alle Bytefolgen bis 3 Bytes, alle 4-Byte-Zeichen, verbotene Woerter in jeder Schreibweise und Lage. */
#define main fuzz_main
#include "fuzz_claude.c"
#undef main
static int kodiert(uint32_t u,uint8_t*b){ if(u<0x80){ b[0]=u; return 1; } if(u<0x800){ b[0]=0xC0|u>>6; b[1]=0x80|(u&63); return 2; } if(u<0x10000){ b[0]=0xE0|u>>12; b[1]=0x80|(u>>6&63); b[2]=0x80|(u&63); return 3; } b[0]=0xF0|u>>18; b[1]=0x80|(u>>12&63); b[2]=0x80|(u>>6&63); b[3]=0x80|(u&63); return 4; }
static uint8_t gut1[256], gut2[65536], gut3[1<<24];            /* gueltige Zeichen dieser Laenge, aus der Kodierung gewonnen */
int main(void){ long n=0, ja=0; uint8_t b[16]; static uint8_t gut4[1<<21];
  for(uint32_t u=0;u<=0x10FFFF;u++){ if(u<0x20||(u>=0x7F&&u<=0x9F)||(u>=0xD800&&u<=0xDFFF)) continue; int l=kodiert(u,b); if(l==1) gut1[b[0]]=1; else if(l==2) gut2[b[0]<<8|b[1]]=1; else if(l==3) gut3[b[0]<<16|b[1]<<8|b[2]]=1; else gut4[u]=1; }
  if(!name_ok(b,0)) abort();
  for(uint32_t x=0;x<256;x++){ b[0]=x; int s=gut1[x]&&x!=32; n++; ja+=s; if(name_ok(b,1)!=s) abort(); }
  for(uint32_t x=0;x<65536;x++){ b[0]=x>>8; b[1]=x; int s=gut2[x]||(gut1[x>>8]&&gut1[x&255]&&(x>>8)!=32&&(x&255)!=32); n++; ja+=s; if(name_ok(b,2)!=s) abort(); }
  for(uint32_t x=0;x<1u<<24;x++){ b[0]=x>>16; b[1]=x>>8; b[2]=x; int s=gut3[x]||(gut1[x>>16]&&gut2[x&65535])||(gut2[x>>8]&&gut1[x&255])||(gut1[x>>16]&&gut1[x>>8&255]&&gut1[x&255]);
    if(b[0]==32||b[2]==32) s=0; if((b[0]|32)=='d'&&(b[1]|32)=='f'&&(b[2]|32)=='u') s=0; if((b[0]|32)=='l'&&(b[1]|32)=='m'&&(b[2]|32)=='m') s=0; n++; ja+=s; if(name_ok(b,3)!=s) abort(); }
  for(uint32_t x=0xE0000000u;x>=0xE0000000u;x++){ b[0]=x>>24; b[1]=x>>16; b[2]=x>>8; b[3]=x; int s=0; if((b[0]&0xF8)==0xF0&&(b[1]&0xC0)==0x80&&(b[2]&0xC0)==0x80&&(b[3]&0xC0)==0x80) s=gut4[(b[0]&7)<<18|(b[1]&63)<<12|(b[2]&63)<<6|(b[3]&63)]; else if(gut3[x>>8]) s=gut1[b[3]]&&b[3]!=32; n++; ja+=s; if(name_ok(b,4)!=s) abort(); }
  static const char*const W[4]={"ffpvt","dfu","lumos","lmm"}; long w=0;
  for(int k=0;k<4;k++){ int l=strlen(W[k]); for(int gr=0;gr<1<<l;gr++) for(int len=l;len<=12;len++) for(int p=0;p+l<=len;p++) for(int f=0;f<3;f++){ memset(b,"x7-"[f],16); for(int i=0;i<l;i++) b[p+i]=gr>>i&1?W[k][i]-32:W[k][i]; w++; if(name_ok(b,len)) abort(); for(int i=0;i<l;i++){ uint8_t a=b[p+i]; b[p+i]='x'; if(!name_ok(b,len)&&soll_name(b,len)) abort(); b[p+i]=a; } } }
  for(int len=0;len<=30;len++){ uint8_t c[32]; memset(c,'a',32); if(name_ok(c,len)!=(len<=12)) abort(); }
  srand(5); for(long i=0;i<30000000;i++){ int l=0, z=1+R(8); while(z--&&l<13){ int art=R(12); if(art<4) b[l++]=32+R(95); else if(art<10){ uint8_t t[4]; int k=kodiert(R(3)?0xA0+R(0x700):R(2)?0x800+R(0xF800):0x10000+R(0x100000),t); for(int q=0;q<k&&l<14;q++) b[l++]=t[q]; } else b[l++]=rand(); } int s=soll_name(b,l); ja+=s; if(name_ok(b,l)!=s) abort(); n++; }
  printf("OK: name_ok: %ld Bytefolgen (alle mit 1 bis 3 Bytes, alle mit 4 ab E0), %ld erlaubt; %ld Schreibweisen und Lagen der verbotenen Woerter abgelehnt\n",n,ja,w); return 0; }
