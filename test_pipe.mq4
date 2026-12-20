const string pipeName = "TestPipe";     // Pipe name. Matches the name created by an external program.
int pipe = INVALID_HANDLE;

int OnInit()
{
   // Open the named pipe (connect it).
   pipe = FileOpen("\\\\.\\pipe\\" + pipeName, FILE_READ | FILE_WRITE | FILE_BIN | FILE_ANSI);

   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   // Close the pipe.
   FileClose(pipe);
}

// Read one line from the file.
inline string ReadLine(int file)
{
   string s;
   while (1)
   {
      string c = FileReadString(file, 1);
      s += c;
      if (c == "\n") break;
   } 
   
   return s;
}

string json = StringFormat(

      "{\"day_of_week\":%d,\"hour\":%d,\"minutes\":%d,"
      "\"trend\":%.5f,\"rr\":%.5f,\"side\":%.5f,\"anticipation\":%.5f,\"chart_patern\":%.5f,"
      "\"strat_trend\":%.5f,\"patern_candle\":%.5f,"
      "\"analyse_area\":%.5f,\"hedge_strat\":%.5f,"
      "\"sma_50\":%.5f,\"sma_200\":%.5f,\"alignement_tendances\":%.5f,\"bollinger\":%.5f, \"width_BB\":%.5f, \"atr\":%.5f, \"vol_rel\":%.5f, \"rsi\":%.5f}",
      1, 12, 30,
      0, 2, 1, 0, 1, 0, 0,
      0, 1, 0, 1, 1, 1, 1, 1, 1, 1
); 

void OnTick()
{
   // Convert the Bid price to a string
   string s = aseet();//DoubleToString(Bid);

   // Write the string into the pipe.
   FileWriteString(pipe, s + "\r\n");
   
   // Read a line from the pipe and display it in the terminal
   Print(ReadLine(pipe));
   
   s = predict();
   
   FileWriteString(pipe, s + "\r\n");
   
   Print(ReadLine(pipe));

}

string process(){

   return "PROCESSING TEST..";
}

string aseet(){

   return "asset/"+Symbol();
}

string predict(){

   return json;
}