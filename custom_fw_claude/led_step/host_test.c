/* #claude  Logiktest am Mac mit nachgebildeten Registern. */
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <setjmp.h>
#define HOST_TEST
#include "led_step.c"
static uint32_t cnf[32], out; static uint64_t us; static jmp_buf jb; static int scen;
static uint64_t fullus; static uint32_t seen[64]; static int nseen;
static int pressed(void){ uint64_t ms=us/1000;
  if(scen==0) return ms>=3000 && ms<3000+10*1000 && (ms%1000)<200;       /* 9 Druecke + 1 in der Dunkelpause (zaehlt nicht) */
  if(scen==1) return ms>=5000;                                            /* halten */
  if(scen==2) return 0;                                                   /* nie */
  if(scen==3) return 1;                                                   /* klemmt ab Start */
  return ms>=3000 && ms<3010; }                                           /* Prellen 10 ms */
static uint32_t lit(void){ uint32_t m=0; for(int i=0;i<9;i++) if(cnf[pin[i]]==3 && ((out>>pin[i])&1)==high[i]) m|=1u<<i; return m; }
uint32_t rd(uint32_t a){ assert(a==IN); return pressed()?0:1u<<BTN; }
void wr(uint32_t a,uint32_t v){
  if(a==OUTSET) out|=v; else if(a==OUTCLR) out&=~v; else if(a==WDT_RR0) ;
  else { assert(a>=PIN_CNF(0)&&a<=PIN_CNF(31)); int p=(a-PIN_CNF(0))/4; int ok=p==BTN||p==PWR; for(int i=0;i<9;i++) ok|=p==pin[i]; assert(ok); if(p==BTN) assert(v!=3); cnf[p]=v; } }
void delay_us(uint32_t d){ uint32_t m=lit(); assert((m&(m-1))==0); assert(cnf[PWR]==3 && (out>>PWR&1));
  if(m){ if(d>ON_US){ if(nseen&&seen[nseen-1]!=m) fullus=0; fullus+=d; assert(fullus<=10000000); } if(!nseen||seen[nseen-1]!=m) if(nseen<64) seen[nseen++]=m; } us+=d; }
void enter_bootloader(void){ assert(lit()==0); assert(!(out>>PWR&1)); longjmp(jb,1); }
int main(void){ for(scen=0;scen<5;scen++){ us=0;fullus=0;out=0;nseen=0; for(int i=0;i<32;i++)cnf[i]=2;
  if(!setjmp(jb)) run();
  printf("Fall %d: Bootloader nach %.1f s, Kanaele:",scen,us/1e6); for(int i=0;i<nseen;i++) printf(" %d",__builtin_ctz(seen[i])); puts("");
  if(scen==0){ assert(nseen==10); for(int i=0;i<10;i++) assert(seen[i]==1u<<(i%9)); }
  if(scen==1) assert(us>7900000&&us<8100000); else assert(us>=299000000&&us<=301000000);
  if(scen>1) assert(nseen==1); }
  puts("ALLE OK"); }
