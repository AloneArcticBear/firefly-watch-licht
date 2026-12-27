/* #claude  Bewirft die Firmware-Logik am Mac mit Zufallsdaten; der Compiler meldet jeden Speicherfehler. */
#define HOST_TEST
#define SVCALL_AS_NORMAL_FUNCTION
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define mode_t fw_mode_t      /* Name ist auf dem Mac schon vergeben */
#include "main.c"
static int plans; static long shows, uses, offs;
static uint32_t flash[1024]; static int down, volt = 850, lader;
static unsigned R(unsigned n){ return n ? (unsigned)rand() % n : 0; }
uint32_t rd(uint32_t a){ if(a==IN) return (down?0:1u<<BTN)|(lader?0:1u<<CHG); return (a>=ADC+0x100&&a<=ADC+0x114)||a==PWM+0x104; }
void wr(uint32_t a,uint32_t v){ if(a==ADC+4) adc_buf=(int16_t)volt; if(a==PWM+8) for(int i=0;i<4;i++) if(seq[i]>1000) abort(); (void)v; }
const void *flash_ptr(uint32_t a){ (void)a; return flash; }
uint32_t sd_ppi_channel_assign(uint8_t c,const volatile void*e,const volatile void*t){(void)e;(void)t;if(c>1)abort();return 0;} uint32_t sd_ppi_channel_enable_set(uint32_t m){if(m!=3)abort();return rand()%20?0:17;} uint32_t sd_ppi_channel_enable_clr(uint32_t m){if(m!=3)abort();return 0;}
#define OK1 return R(20)==0 ? 17 : 0
static struct { _Alignas(16) uint8_t b[80]; } q[8]; static int qh_, qt_; static uint32_t soc[4]; static int sn;
uint32_t sd_ble_evt_get(uint8_t*d,uint16_t*l){ if(qh_==qt_) return 5; if(*l<71) abort(); memcpy(d,q[qt_++%8].b,71); return 0; }
uint32_t sd_evt_get(uint32_t*e){ if(!sn) return 5; *e=soc[--sn]; return 0; }
uint32_t sd_softdevice_enable(nrf_clock_lf_cfg_t const*c,nrf_fault_handler_t f){(void)c;(void)f;return 0;}
uint32_t sd_ble_enable(ble_enable_params_t*p,uint32_t*r){(void)p;(void)r;return 0;}
uint32_t sd_ble_gap_device_name_set(ble_gap_conn_sec_mode_t const*a,uint8_t const*b,uint16_t c){(void)a;(void)b;(void)c;return 0;}
uint32_t sd_ble_uuid_vs_add(ble_uuid128_t const*a,uint8_t*t){static uint8_t n=2;(void)a;*t=n++;return 0;}
uint32_t sd_ble_gap_adv_data_set(uint8_t const*a,uint8_t n,uint8_t const*b,uint8_t m){ static volatile uint8_t x; for(int i=0;i<n;i++)x+=a[i]; for(int i=0;i<m;i++)x+=b[i]; return 0;}
uint32_t sd_ble_gap_adv_start(ble_gap_adv_params_t const*p){(void)p;OK1;} uint32_t sd_ble_gap_adv_stop(void){OK1;}
uint32_t sd_ble_gap_address_get(ble_gap_addr_t*a){memset(a,1,sizeof*a);return 0;} uint32_t sd_ble_gap_address_set(uint8_t m,ble_gap_addr_t const*a){(void)m;(void)a;return 0;}
uint32_t sd_ble_gap_authenticate(uint16_t c,ble_gap_sec_params_t const*s){(void)c;(void)s;OK1;}
uint32_t sd_ble_gap_sec_params_reply(uint16_t c,uint8_t s,ble_gap_sec_params_t const*p,ble_gap_sec_keyset_t const*k){(void)c;(void)s;(void)p;(void)k;OK1;}
uint32_t sd_ble_gap_sec_info_reply(uint16_t c,ble_gap_enc_info_t const*e,ble_gap_irk_t const*i,ble_gap_sign_info_t const*s){(void)c;(void)e;(void)i;(void)s;OK1;}
uint32_t sd_ble_gap_disconnect(uint16_t c,uint8_t r){(void)c;(void)r;OK1;} uint32_t sd_ble_gap_conn_param_update(uint16_t c,ble_gap_conn_params_t const*p){(void)c;(void)p;OK1;}
uint32_t sd_ble_gatts_sys_attr_get(uint16_t c,uint8_t*p,uint16_t*l,uint32_t f){(void)c;(void)f; memset(p,7,*l); if(R(4)) *l=20; return R(5)?0:12;}
uint32_t sd_ble_gatts_sys_attr_set(uint16_t c,uint8_t const*p,uint16_t l,uint32_t f){(void)c;(void)p;(void)l;(void)f;return 0;}
uint32_t sd_ble_user_mem_reply(uint16_t c,ble_user_mem_block_t const*b){(void)c;(void)b;return 0;} uint32_t sd_ble_gattc_hv_confirm(uint16_t c,uint16_t h){(void)c;(void)h;return 0;}
uint32_t sd_flash_page_erase(uint32_t p){ if(p!=0x27)abort(); if(R(4)==0)return 17; soc[sn++]=R(6)?NRF_EVT_FLASH_OPERATION_SUCCESS:NRF_EVT_FLASH_OPERATION_ERROR; return 0;}
uint32_t sd_flash_write(uint32_t*const d,uint32_t const*const s,uint32_t n){ if((uintptr_t)d!=0x27000||n*4!=sizeof(store_t))abort(); memcpy(flash,s,n*4); soc[sn++]=NRF_EVT_FLASH_OPERATION_SUCCESS; return 0;}
uint32_t sd_ble_gattc_primary_services_discover(uint16_t c,uint16_t s,ble_uuid_t const*u){(void)c;(void)s;(void)u;OK1;}
uint32_t sd_ble_gattc_characteristics_discover(uint16_t c,ble_gattc_handle_range_t const*r){(void)c;(void)r;OK1;}
uint32_t sd_ble_gattc_descriptors_discover(uint16_t c,ble_gattc_handle_range_t const*r){(void)c;(void)r;OK1;}
uint32_t sd_ble_gattc_write(uint16_t c,ble_gattc_write_params_t const*w){(void)c;(void)w;OK1;}
uint32_t sd_ble_gatts_service_add(uint8_t t,ble_uuid_t const*u,uint16_t*h){(void)t;(void)u;*h=1;return 0;}
uint32_t sd_ble_gatts_characteristic_add(uint16_t s,ble_gatts_char_md_t const*m,ble_gatts_attr_t const*a,ble_gatts_char_handles_t*h){ static uint16_t n=16; (void)s;(void)m; uint8_t t[200]; memcpy(t,a->p_value,a->init_len); h->value_handle=n++; h->cccd_handle=n++; return 0;}
uint32_t sd_ble_gatts_value_set(uint16_t c,uint16_t h,ble_gatts_value_t*v){(void)c;(void)h; uint8_t t[200]; memcpy(t,v->p_value,v->len); return 0;}
uint32_t sd_ble_gatts_hvx(uint16_t c,ble_gatts_hvx_params_t const*p){(void)c; uint8_t t[20]; memcpy(t,p->p_data,*p->p_len); OK1;}
int main(int ac,char**av){ srand(ac>1?atoi(av[1]):1); long N=ac>2?atol(av[2]):600000; for(int i=0;i<1024;i++) flash[i]=R(3)?0xFFFFFFFFu:(uint32_t)rand(); if(R(2)){ cfg_t*f=(void*)&flash[19]; f->ver=1+R(2); flash[18]=CFG_MAGIC; flash[36]=fnv(f,68); } if(R(2)) flash[63]=fnv(&flash[41],88); app_init(); long dimm=0,fahr=0,ride_ok=1,kop[3]={0},pads=0,abos=0,ladt=0,cmds=0,okc=0,rdy=0;
  static const uint16_t ids[]={BLE_GAP_EVT_CONNECTED,BLE_GAP_EVT_DISCONNECTED,BLE_GAP_EVT_SEC_PARAMS_REQUEST,BLE_GAP_EVT_SEC_INFO_REQUEST,BLE_GAP_EVT_AUTH_STATUS,BLE_GAP_EVT_CONN_SEC_UPDATE,BLE_GATTC_EVT_PRIM_SRVC_DISC_RSP,BLE_GATTC_EVT_CHAR_DISC_RSP,BLE_GATTC_EVT_DESC_DISC_RSP,BLE_GATTC_EVT_WRITE_RSP,BLE_GATTC_EVT_HVX,BLE_GATTS_EVT_WRITE,BLE_GATTS_EVT_TIMEOUT};
  for(long k=0;k<N;k++){ if(R(3)==0){ uint8_t*b=q[qh_++%8].b; memset(b,0,80); for(int i=4;i<71;i++) b[i]=R(2)?(uint8_t)rand():(uint8_t)R(4); ble_evt_t*e=(void*)b; e->header.evt_id=ids[R(13)]; if(R(3)==0) e->header.evt_id=BLE_GATTS_EVT_WRITE;
      if(e->header.evt_id==BLE_GAP_EVT_CONNECTED&&conn!=BLE_CONN_HANDLE_INVALID) e->header.evt_id=BLE_GATTC_EVT_HVX; if(e->header.evt_id==BLE_GAP_EVT_DISCONNECTED&&R(20)) e->header.evt_id=BLE_GATTC_EVT_WRITE_RSP;
      if(pairing==1&&role==ROLE_PHONE&&conn!=BLE_CONN_HANDLE_INVALID&&R(20)==0) e->header.evt_id=BLE_GAP_EVT_AUTH_STATUS; if(e->header.evt_id==BLE_GAP_EVT_AUTH_STATUS&&R(2)) e->evt.gap_evt.params.auth_status.auth_status=0,e->evt.gap_evt.params.auth_status.bonded=1;
      if(e->header.evt_id==BLE_GAP_EVT_SEC_INFO_REQUEST&&R(2)) e->evt.gap_evt.params.sec_info_request.master_id=store.s.bond[role&1].key.master_id; if(e->header.evt_id==BLE_GAP_EVT_CONN_SEC_UPDATE&&R(2)) e->evt.gap_evt.params.conn_sec_update.conn_sec.sec_mode.lv=2;
      ble_gattc_evt_t*g=&e->evt.gattc_evt; if(R(4)) g->gatt_status=0;
      if(e->header.evt_id==BLE_GATTC_EVT_PRIM_SRVC_DISC_RSP) g->params.prim_srvc_disc_rsp.count=1; else if(e->header.evt_id==BLE_GATTC_EVT_CHAR_DISC_RSP){ g->params.char_disc_rsp.count=1+R(3); for(int i=0;i<g->params.char_disc_rsp.count;i++) g->params.char_disc_rsp.chars[i].uuid=uuid[1+i]; } else if(e->header.evt_id==BLE_GATTC_EVT_DESC_DISC_RSP){ g->params.desc_disc_rsp.count=1+R(4); for(int i=0;i<g->params.desc_disc_rsp.count;i++){ g->params.desc_disc_rsp.descs[i].uuid.uuid=0x2902; g->params.desc_disc_rsp.descs[i].uuid.type=1; } }
      else if(e->header.evt_id==BLE_GATTC_EVT_HVX){ ble_gattc_evt_hvx_t*x=&g->params.hvx; x->len=R(21); x->handle=h_val[R(2)?1:3]; if(x->handle==h_val[1]) x->len=8; else if(!resp_n&&R(2)) memcpy(x->data,req,5); }
      else if(e->header.evt_id==BLE_GATTS_EVT_WRITE){ ble_gatts_evt_write_t*w=&e->evt.gatts_evt.params.write; w->len=R(21); uint16_t H[6]={h_bas.cccd_handle,h_bas.cccd_handle,h_cmd.value_handle,h_cmd.value_handle,h_status.cccd_handle,h_csc.cccd_handle}; w->handle=H[R(6)]; if(R(2)) w->data[0]=1; static const uint8_t C[]={2,3,4,0x10,0x11,0x12,0x21,0x30,0x20,0x31,0x32,0x33,0x35,0x36,0x37}; if(R(8)) w->data[0]=C[R(15)]; if(w->data[0]==0x37&&R(2)) w->len=1; if(w->data[0]==0x36&&R(2)) w->len=1; if(w->data[0]==0x35&&R(3)){ w->len=2; w->data[1]=R(5); } if(w->data[0]==0x31&&R(2)){ w->len=5; uint32_t t=R(604800); memcpy(w->data+1,&t,4); } if(w->data[0]==3&&R(2)) w->len=16; if(w->data[0]==0x32&&R(3)){ w->len=2+4*(1+R(4)); w->data[1]=R(4)?R(8):R(256); } if(w->data[0]==0x33&&R(4)){ w->len=10; w->data[1]=R(3)?R(12):R(140); if(R(4)) for(int i=0;i<(w->data[1]>128?128:w->data[1]);i++){ plan[i].on=R(30000); plan[i].off=plan[i].on+1+R(2000); } uint32_t b=clock0+ticks/32-R(900000); uint16_t l=R(3)?33000+R(31000):R(65536); memcpy(w->data+2,&b,4); memcpy(w->data+6,&l,2); uint16_t c=w->data[1]>128?0:crc16((uint8_t*)plan,w->data[1]*4u); w->data[8]=c; w->data[9]=c>>8; if(l&&l<=PLAN_LEN&&w->data[1]<=128) plans++; } if(w->data[0]==0x11&&R(2)){ stage.ver=3; uint16_t c=crc16((uint8_t*)&stage,sizeof stage); w->len=3; w->data[1]=c; w->data[2]=c>>8; } if(role==ROLE_SETUP&&w->handle==h_cmd.value_handle) cmds++; } }
    if(R(200)==0) down=!down; if(R(400)==0) lader=!lader; if(R(3000)==0) ticks+=R(90000)*32; if(R(5000)==0) volt=650+R(300); ticks+=R(3)==0?1+R(R(100)?2:3000):0; app_poll(); okc+=last_ok; rdy+=anc==A_READY; pads+=pad_on; abos+=bas_attr_n!=0; kop[pairing]++; if(dim<DIM_MIN||dim>100||dim_to<DIM_MIN||dim_to>100) abort(); dimm+=dim<100; for(int i=0;i<RIDES;i++) if(ride[i].at&0xC000||(ride[i].at&0x7FF)>1439||(i&&ride[i].min&&!ride[i-1].min&&ride_ok)) abort(); fahr+=ride[0].min!=0; ladt+=bas_sub&&resumed;
    if(quit){ quit=0; down=0; ticks=0; } if(role!=ROLE_SETUP&&R(60)==0) setup_enter(); if(R(3000)==0) want_role=base_role();
    if(cfg.mode_count<1||cfg.mode_count>5||cfg.start_mode>=cfg.mode_count||cur_mode>=5||cfg.trigger>1) abort(); { int p=bat_percent(); if((p<1||p>100)&&p!=255) abort(); if(show==SH_BAT&&(show_n<0||show_n>10)) abort(); unsigned u=rate(); if(u<30||u>900) abort(); for(int i=0;i<5;i++) if(lv[i]>100||(show&&lv[i]>10)) abort(); day_t e; int z=predict(1+R(40000),&e); if(z<-1||z>100) abort(); shows+=show!=0; uses+=today_load!=0; offs+=asleep; if(asleep&&(light||preview)) abort(); if(asleep&&!show&&(lv[0]|lv[1]|lv[2]|lv[3]|lv[4])) abort(); } for(int i=0;i<5;i++) for(int j=0;j<5;j++) if(cfg.m[i].level[j]>100||(cfg.m[i].fx[j]&15)>10||cfg.m[i].speed[j]<5||cfg.m[i].speed[j]>160) abort(); }
  printf("OK: %ld Runden, %ld Mac-Befehle, %ld Runden mit Erfolg, %ld Runden iPhone bereit, %d Plaene, %ld Anzeige, %ld Verbrauch, %ld ganz aus, %ld Pad, %ld Abo, %ld Abo wieder da, %ld/%ld koppeln, %ld gedimmt, %ld Fahrten\n",N,cmds,okc,rdy,plans,shows,uses,offs,pads,abos,ladt,kop[1],kop[2],dimm,fahr); return 0; }
